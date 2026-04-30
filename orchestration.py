#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Sales Insight Engine - Async LangGraph Orchestration Module
Implements the stateful workflow for synthesizing churn intelligence using async patterns.
All I/O operations enforce UTF-8 encoding compliance and ASCII-only string literals.
"""

import os
import sys
import json
import logging
import asyncio
import uuid
import re
from typing import Dict, List, Any, Optional, TypedDict, Literal, Union
from datetime import datetime

from langgraph.graph import StateGraph, END
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage
from tenacity import retry, stop_after_attempt, wait_exponential

# Import tools from tools.py
from tools import get_customer_metrics, search_customer_history, get_portfolio_metrics, search_global_history, list_customers

# Module-level LLM singletons — constructed once, reused across all node invocations
_llm_mini = ChatOpenAI(model="gpt-4o-mini", temperature=0, timeout=30)
_llm_full = ChatOpenAI(model="gpt-4o", temperature=0, timeout=30)

# Configure logging with UTF-8 encoding
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)

# Ensure UTF-8 encoding for all I/O operations
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

def encode_apostrophes(text: str) -> str:
    """Encode apostrophes as &apos; per PLAN.md rules."""
    if not isinstance(text, str):
        return text
    return text.replace("'", "&#39;")


def _parse_llm_json(content: str) -> dict:
    """Strip markdown fences from an LLM response and parse JSON.

    Applies a regex fallback so all three nodes share one robust parser.
    """
    content = content.strip()
    if content.startswith("```"):
        # Drop opening fence line (```json or ```)
        content = content.split("\n", 1)[-1]
        # Drop closing fence
        if content.endswith("```"):
            content = content[: content.rfind("```")].strip()
    json_match = re.search(r"\{.*\}", content, re.DOTALL)
    if json_match:
        return json.loads(json_match.group(0))
    return json.loads(content)

# ======================
# 1. SalesAgentState
# ======================

class SalesAgentState(TypedDict):
    """
    State container for the Sales Insight Engine agent workflow.
    """
    customer_id: str
    query: str
    query_scope: Optional[Literal["specific", "global", "list"]]
    customer_metrics: Optional[Dict[str, Any]]
    customer_history: Optional[List[Dict[str, Any]]]
    insights: Optional[List[str]]
    executive_brief: Optional[str]
    next_step: Literal["planner", "synthesizer", "reflection", "end", "error"]
    error: Optional[str]

# ======================
# 2. Async Planner Node
# ======================

async def planner_node(state: SalesAgentState) -> SalesAgentState:
    """
    Async Planner Node:
    - Scope Detection: Distinguish specific-customer vs. global/portfolio queries.
    - Identity Resolution: Resolve customer name to UUID when scope is specific.
    - Dynamic Dispatch: Route to customer tools or portfolio tools based on scope.
    - Parallel Tool Execution: asyncio.gather() for all tool calls.
    """
    logger.info(f"Planner Node | query='{state['query'][:80]}'")

    llm = _llm_mini

    intent_prompt = f"""
    Analyze the following sales query: "{state['query']}"

    Tasks:
    1. Determine the SCOPE — choose exactly one:
       - "specific" — The query is about ONE named customer.
         Examples: "Tell me about Dodd-Holt", "What is Acme Corp&#39;s churn risk?"
       - "list" — The query asks for a RANKED or FILTERED LIST of customers.
         Examples: "Which customers are most likely to churn?", "Top 5 accounts by ACV",
         "Show me all at-risk customers", "Which companies have contracts expiring soon?"
       - "global" — The query asks for aggregate portfolio metrics or cross-customer themes
         WITHOUT listing specific entities.
         Examples: "What is our total ACV?", "What are the most common complaints?",
         "How many customers are at risk?", "What is portfolio health?"

    2. If scope is "specific", extract the customer name (or null).

    3. If scope is "list", extract filter criteria:
       - status: "at_risk" | "active" | "churned" | null (null = all statuses)
       - limit: integer (default 5 if the query says "top X" or similar, else 10)
       - order_by: "annual_contract_value" (default) — use this unless query implies a different sort

    4. Determine which data is needed:
       - "metrics" — Hard structured data (ACV, status, sector counts / customer list).
       - "history" — Soft qualitative data (sentiment, transcripts, tickets).
       - "both" — Both.

    Return ONLY valid JSON (no markdown fences):
    {{
        "scope": "specific" | "list" | "global",
        "customer_name": "extracted name or null",
        "needs": "metrics" | "history" | "both",
        "list_filters": {{
            "status": "at_risk" | "active" | "churned" | null,
            "limit": 10,
            "order_by": "annual_contract_value"
        }}
    }}
    """

    try:
        response = await llm.ainvoke([HumanMessage(content=intent_prompt)])
        intent = _parse_llm_json(response.content)
        logger.info(f"Planner intent: {intent}")

        scope: str = intent.get("scope", "global")
        needs: str = intent.get("needs", "both")
        customer_id: str = state.get("customer_id", "unknown")

        # ── LIST PATH ─────────────────────────────────────────────────────────
        if scope == "list":
            lf = intent.get("list_filters") or {}
            list_status = lf.get("status")
            list_limit = int(lf.get("limit") or 10)
            list_order = lf.get("order_by") or "annual_contract_value"
            logger.info(
                "List scope | status=%s limit=%d order=%s", list_status, list_limit, list_order
            )

            # Always fetch the customer list; also fetch portfolio context when needs=both
            gather_map: Dict[str, Any] = {
                "list": list_customers.ainvoke({
                    "status": list_status,
                    "order_by": list_order,
                    "order_desc": True,
                    "limit": list_limit,
                })
            }
            if needs in ("metrics", "both"):
                gather_map["portfolio"] = get_portfolio_metrics.ainvoke({})

            keys = list(gather_map.keys())
            values = await asyncio.gather(*gather_map.values())
            gathered: Dict[str, Any] = dict(zip(keys, values))

            # Pack both results into customer_metrics so the synthesizer can access them
            return {
                **state,
                "customer_id": "list",
                "query_scope": "list",
                "customer_metrics": {
                    "list": gathered.get("list"),
                    "portfolio": gathered.get("portfolio"),
                },
                "customer_history": None,
                "next_step": "synthesizer",
            }

        # ── SPECIFIC CUSTOMER PATH ─────────────────────────────────────────────
        if scope == "specific":
            extracted_name = intent.get("customer_name")
            if extracted_name and (not customer_id or customer_id == "unknown"):
                customer_id = extracted_name
                logger.info(f"Extracted customer name: '{customer_id}'")

            resolved_metrics: Optional[Dict[str, Any]] = None
            is_uuid = False
            try:
                if customer_id and customer_id != "unknown":
                    uuid.UUID(str(customer_id))
                    is_uuid = True
            except (ValueError, TypeError):
                is_uuid = False

            if not is_uuid and customer_id and customer_id != "unknown":
                logger.info(f"Resolving name '{customer_id}' to UUID")
                try:
                    resolved_metrics = await get_customer_metrics.ainvoke({"customer_id": customer_id})
                except Exception as e:
                    logger.error(f"Tool ainvoke resolution failed: {e}")
                    direct_fn = getattr(get_customer_metrics, "coroutine", None) or getattr(get_customer_metrics, "func", None)
                    if direct_fn:
                        try:
                            resolved_metrics = await direct_fn(customer_id=customer_id)
                        except Exception as e2:
                            logger.error(f"Direct coroutine resolution also failed: {e2}")

                if resolved_metrics and "id" in resolved_metrics:
                    customer_id = resolved_metrics["id"]
                    logger.info(f"Resolved to UUID: {customer_id}")
                else:
                    logger.warning(f"Could not resolve '{customer_id}'; falling back to global scope")
                    scope = "global"

            if scope == "specific" and customer_id and customer_id != "unknown":
                gather_map = {}
                if not resolved_metrics and needs in ("metrics", "both"):
                    gather_map["metrics"] = get_customer_metrics.ainvoke({"customer_id": customer_id})
                if needs in ("history", "both"):
                    gather_map["history"] = search_customer_history.ainvoke({
                        "customer_id": customer_id,
                        "query": state["query"],
                    })

                gathered = {}
                if gather_map:
                    keys = list(gather_map.keys())
                    values = await asyncio.gather(*gather_map.values())
                    gathered = dict(zip(keys, values))

                return {
                    **state,
                    "customer_id": customer_id,
                    "query_scope": "specific",
                    "customer_metrics": resolved_metrics or gathered.get("metrics"),
                    "customer_history": gathered.get("history"),
                    "next_step": "synthesizer",
                }

        # ── GLOBAL / PORTFOLIO PATH ────────────────────────────────────────────
        logger.info("Global scope — dispatching portfolio tools")
        gather_map = {}
        if needs in ("metrics", "both"):
            gather_map["metrics"] = get_portfolio_metrics.ainvoke({})
        if needs in ("history", "both"):
            gather_map["history"] = search_global_history.ainvoke({"query": state["query"]})

        gathered = {}
        if gather_map:
            keys = list(gather_map.keys())
            values = await asyncio.gather(*gather_map.values())
            gathered = dict(zip(keys, values))

        return {
            **state,
            "customer_id": "portfolio",
            "query_scope": "global",
            "customer_metrics": gathered.get("metrics"),
            "customer_history": gathered.get("history"),
            "next_step": "synthesizer",
        }

    except Exception as e:
        logger.error(f"Planner Node Error: {str(e)}")
        return {**state, "error": str(e), "next_step": "error"}

# ======================
# 3. Async Synthesizer Node
# ======================

async def synthesizer_node(state: SalesAgentState) -> SalesAgentState:
    """
    Async Synthesizer Node:
    - Global scope: Portfolio Intelligence Brief using aggregate metrics + cross-customer history.
    - Specific scope: Executive Brief using Hard-vs-Soft comparison for one customer.
    """
    logger.info(f"Synthesizer Node | scope={state.get('query_scope')}")

    llm = _llm_full
    metrics = state.get("customer_metrics")
    history = state.get("customer_history")
    scope = state.get("query_scope", "global")

    # ── LIST SYNTHESIS ────────────────────────────────────────────────────────
    if scope == "list":
        list_result = (metrics or {}).get("list") or {}
        portfolio_ctx = (metrics or {}).get("portfolio")
        customers = list_result.get("customers", [])
        total = list_result.get("total", len(customers))

        customers_str = json.dumps(customers, indent=2) if customers else "No customers retrieved."
        portfolio_str = json.dumps(portfolio_ctx, indent=2) if portfolio_ctx else "No portfolio context available."

        prompt = f"""
        Generate a ranked customer list brief for the Sales VP.

        Original query: "{state['query']}"

        Customer List ({total} total matching records, showing {len(customers)}):
        {customers_str}

        Portfolio Context (for benchmarking):
        {portfolio_str}

        Requirements:
        1. Answer the query directly — list the customers by rank with concrete data (name, ACV, status).
        2. For each customer include a one-sentence insight explaining WHY they rank here.
        3. Add a short "Summary" section (2-3 sentences) with portfolio-level context.
        4. Do not fabricate data — only use what is in the provided JSON.
        5. Encode all apostrophes as &#39; in the final text.

        Return ONLY valid JSON:
        {{
            "insights": ["insight 1", "insight 2", "insight 3"],
            "executive_brief": "Full ranked-list brief..."
        }}
        """

    # ── GLOBAL / PORTFOLIO SYNTHESIS ──────────────────────────────────────────
    elif scope == "global":
        metrics_str = json.dumps(metrics, indent=2) if metrics else "No portfolio metrics retrieved."
        # Limit history to first 8 records to keep prompt concise
        history_sample = (history or [])[:8]
        history_str = json.dumps(history_sample, indent=2) if history_sample else "No portfolio history retrieved."

        prompt = f"""
        Generate a Portfolio Intelligence Brief for the Sales VP.

        Original query: "{state['query']}"

        Portfolio Metrics (aggregate across all customers):
        {metrics_str}

        Sample Customer History / Sentiment (cross-portfolio):
        {history_str}

        Requirements:
        1. Answer the query directly using the provided data and concrete numbers.
        2. Structure the response with a "Portfolio Health" section and an "Action Items" section.
        3. Surface 3 actionable insights grounded in the data.
        4. If qualitative history is available, identify recurring themes across customers.
        5. Encode all apostrophes as &#39; in the final text.

        Return ONLY valid JSON:
        {{
            "insights": ["insight 1", "insight 2", "insight 3"],
            "executive_brief": "Full portfolio intelligence brief..."
        }}
        """

    # ── SPECIFIC CUSTOMER — NO DATA FOUND ─────────────────────────────────────
    elif not metrics and not history:
        logger.warning("Specific scope but no customer data; returning fallback.")
        return {
            **state,
            "insights": ["No customer data found."],
            "executive_brief": "Unable to locate data for the specified customer. Verify the name and try again.",
            "next_step": "end",
        }

    # ── SPECIFIC CUSTOMER — METRICS ONLY ──────────────────────────────────────
    elif metrics and not history:
        logger.info("Generating Metrics-Only Brief")
        metrics_str = json.dumps(metrics, indent=2)
        prompt = f"""
        Generate a Metrics-Only Executive Brief for Customer: {state.get('customer_id', 'Unknown')}

        Hard Metrics (SQL):
        {metrics_str}

        Requirements:
        1. Focus on the provided SQL metrics (ACV, status, sector).
        2. Identify risks or opportunities from the numbers alone.
        3. No generic lists — focus on this specific customer.
        4. Encode all apostrophes as &#39; in the final text.

        Return ONLY valid JSON:
        {{
            "insights": ["insight 1", "insight 2"],
            "executive_brief": "Full metrics-only brief..."
        }}
        """

    # ── SPECIFIC CUSTOMER — HARD + SOFT DATA ──────────────────────────────────
    else:
        logger.info("Generating Hard-vs-Soft Executive Brief")
        metrics_str = json.dumps(metrics, indent=2)
        history_str = json.dumps((history or [])[:10], indent=2)
        prompt = f"""
        Generate an Executive Brief for Customer: {state.get('customer_id', 'Unknown')}

        Hard Metrics (SQL):
        {metrics_str}

        Soft Sentiment (Vector search results):
        {history_str}

        Requirements:
        1. Use a "Hard vs. Soft" comparison format.
        2. Bridge SQL metrics (ACV, status) with Vector sentiment (QBR transcripts, tickets).
        3. Identify specific churn risks or expansion opportunities.
        4. No generic lists — focus on this specific customer.
        5. Encode all apostrophes as &#39; in the final text.

        Return ONLY valid JSON:
        {{
            "insights": ["insight 1", "insight 2"],
            "executive_brief": "Full brief..."
        }}
        """

    try:
        data = _parse_llm_json((await llm.ainvoke([HumanMessage(content=prompt)])).content)
        return {
            **state,
            "insights": [encode_apostrophes(i) for i in data.get("insights", [])],
            "executive_brief": encode_apostrophes(data.get("executive_brief", "")),
            "next_step": "reflection",
        }
    except Exception as e:
        logger.error(f"Synthesizer Node Error: {str(e)}")
        return {**state, "error": str(e), "next_step": "error"}

# ======================
# 4. Async Reflection Node
# ======================

async def reflection_node(state: SalesAgentState) -> SalesAgentState:
    """
    Async Reflection Node:
    - Fact-check the executive brief against the retrieved state data to prevent hallucinations.
    """
    logger.info("Reflection Node verifying brief accuracy")
    logger.info(f"Input State Metrics: {state.get('customer_metrics')}")
    logger.info(f"Input State History: {state.get('customer_history')}")
    
    llm = _llm_mini

    verification_prompt = f"""
    Fact-check the following Executive Brief against the Source Data.
    
    Source Data (Metrics):
    {json.dumps(state.get("customer_metrics"))}
    
    Source Data (History):
    {json.dumps(state.get("customer_history"))}
    
    Executive Brief:
    {state.get("executive_brief")}
    
    Task:
    Identify any hallucinations or data mismatches. If the brief is accurate, return "VALID".
    If inaccurate, provide a corrected version of the brief.
    
    Return JSON format:
    {{
        "status": "VALID" | "CORRECTED",
        "corrected_brief": "..."
    }}
    """
    
    try:
        data = _parse_llm_json((await llm.ainvoke([HumanMessage(content=verification_prompt)])).content)
        
        final_brief = state["executive_brief"]
        if data.get("status") == "CORRECTED":
            logger.warning("Reflection Node detected inaccuracies; applying corrections.")
            final_brief = encode_apostrophes(data.get("corrected_brief", final_brief))
            
        return {
            **state,
            "executive_brief": final_brief,
            "next_step": "end"
        }
    except Exception as e:
        logger.error(f"Reflection Node Error: {str(e)}")
        # On reflection error, we still return the state but maybe mark it
        return {**state, "next_step": "end"}

# ======================
# 5. Error Node
# ======================

async def error_node(state: SalesAgentState) -> SalesAgentState:
    """Handles error states."""
    logger.error(f"Workflow Error: {state.get('error')}")
    return {**state, "next_step": "end"}

# ======================
# 6. Graph Construction
# ======================

def build_sales_agent_graph() -> StateGraph:
    """Constructs the LangGraph workflow."""
    workflow = StateGraph(SalesAgentState)
    
    workflow.add_node("planner", planner_node)
    workflow.add_node("synthesizer", synthesizer_node)
    workflow.add_node("reflection", reflection_node)
    workflow.add_node("error", error_node)
    
    workflow.set_entry_point("planner")
    
    workflow.add_conditional_edges(
        "planner",
        lambda x: x["next_step"],
        {
            "synthesizer": "synthesizer",
            "error": "error"
        }
    )
    
    workflow.add_conditional_edges(
        "synthesizer",
        lambda x: x["next_step"],
        {
            "reflection": "reflection",
            "end": END,
            "error": "error"
        }
    )
    
    workflow.add_conditional_edges(
        "reflection",
        lambda x: x["next_step"],
        {
            "end": END,
            "error": "error"
        }
    )
    
    workflow.add_edge("error", END)
    
    return workflow.compile()

# ======================
# 7. Exported Async Entry Point
# ======================

_graph_singleton = None

async def generate_sales_insights(customer_id: str, query: str) -> Dict[str, Any]:
    """
    Async entry point for the Next.js API.
    Handles the prompt: "Generate an Executive Brief for Dodd-Holt comparing metrics to QBR sentiment."
    """
    global _graph_singleton
    if _graph_singleton is None:
        _graph_singleton = build_sales_agent_graph()

    logger.info(f"Starting insight generation for {customer_id}")

    initial_state: SalesAgentState = {
        "customer_id": customer_id,
        "query": query,
        "query_scope": None,
        "customer_metrics": None,
        "customer_history": None,
        "insights": None,
        "executive_brief": None,
        "next_step": "planner",
        "error": None,
    }

    graph = _graph_singleton

    try:
        # Execute the graph asynchronously
        final_state = await graph.ainvoke(initial_state)
        logger.debug(f"Agent response keys: {list(final_state.keys())}")
        
        # Temporary Hard-coded Test (uncomment to force success)
        # if not final_state.get("executive_brief"):
        #     final_state["executive_brief"] = "HARD-CODED TEST BRIEF: Dodd-Holt is showing strong SaaS metrics but migration concerns persist."
            
        return final_state
    except Exception as e:
        logger.error(f"Graph Execution Failed: {str(e)}")
        return {**initial_state, "error": str(e)}

if __name__ == "__main__":
    # Simple test runner
    async def main():
        test_query = "Generate an Executive Brief for Dodd-Holt comparing metrics to QBR sentiment."
        result = await generate_sales_insights("unknown", test_query)
        print(json.dumps(result, indent=2))

    asyncio.run(main())
