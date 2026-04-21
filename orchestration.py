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
from tools import get_customer_metrics, search_customer_history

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
    - Intent Detection: Use gpt-4o-mini to analyze the query.
    - Identity Resolution: Resolve name to customer_id if needed.
    - Tool Dispatch: Decide whether to fetch Metrics, History, or Both.
    - Parallel Tool Execution: Use asyncio.gather().
    """
    logger.info(f"Planner Node processing query: {state['query']}")
    logger.info(f"Current State Metrics: {state.get('customer_metrics')}")
    logger.info(f"Current State History: {state.get('customer_history')}")
    
    llm = _llm_mini

    # Intent Detection & Identity Resolution Prompt
    intent_prompt = f"""
    Analyze the following sales query: "{state['query']}"
    
    Tasks:
    1. Determine if the query refers to a specific customer by name (e.g., "Dodd-Holt") or ID.
    2. Decide which tools are needed:
       - "metrics": For hard data (ACV, status, sector).
       - "history": For soft data (sentiment, transcripts, tickets).
       - "both": If the query requires comparing metrics to sentiment.
    
    Return JSON format:
    {{
        "customer_name": "extracted name or null",
        "needs": "metrics" | "history" | "both"
    }}
    """
    
    try:
        # Intent Detection
        response = await llm.ainvoke([HumanMessage(content=intent_prompt)])
        intent = _parse_llm_json(response.content)
        
        customer_id = state.get("customer_id")
        
        # Identity Resolution: If name provided instead of UUID
        if intent.get("customer_name") and (not customer_id or customer_id == "unknown"):
            logger.info(f"Resolving identity for: {intent['customer_name']}")
            customer_id = intent["customer_name"]
        
        # Robust Name Resolution: If customer_id is not a UUID, resolve it first
        # This ensures search_customer_history gets a valid UUID.
        resolved_metrics = None
        is_uuid = False
        try:
            if customer_id and customer_id != "unknown":
                uuid.UUID(str(customer_id))
                is_uuid = True
        except (ValueError, TypeError):
            is_uuid = False

        if not is_uuid and customer_id and customer_id != "unknown":
            logger.info(f"Customer ID '{customer_id}' is not a UUID. Resolving via get_customer_metrics...")
            try:
                from tools import get_customer_metrics as gcm_tool
                resolved_metrics = await gcm_tool.ainvoke({"customer_id": customer_id})
            except Exception as e:
                logger.error(f"Resolution ainvoke failed: {e}. Trying direct coroutine call...")
                from tools import get_customer_metrics as gcm_tool_fallback
                # For async @tool functions LangChain stores the coroutine in .coroutine, not .func
                direct_fn = gcm_tool_fallback.coroutine or gcm_tool_fallback.func
                if direct_fn is None:
                    logger.error("Could not resolve tool coroutine; skipping resolution")
                else:
                    resolved_metrics = await direct_fn(customer_id=customer_id)
                
            if resolved_metrics and "id" in resolved_metrics:
                customer_id = resolved_metrics["id"]
                logger.info(f"Resolved to UUID: {customer_id}")
            else:
                logger.warning(f"Could not resolve UUID for '{customer_id}'")

        # Handle "unknown" customer_id for global queries
        if customer_id == "unknown":
            logger.info("Global query detected (customer_id is 'unknown'). Skipping customer-specific tool calls.")
            return {
                **state,
                "customer_id": "unknown",
                "customer_metrics": None,
                "customer_history": None,
                "next_step": "synthesizer"
            }

        needs = intent.get("needs", "both")

        # Build only the coroutines actually needed, keyed by name
        gather_map: Dict[str, Any] = {}
        if not resolved_metrics and needs in ["metrics", "both"]:
            gather_map["metrics"] = get_customer_metrics.ainvoke({"customer_id": customer_id})
        if needs in ["history", "both"]:
            gather_map["history"] = search_customer_history.ainvoke({
                "customer_id": customer_id,
                "query": state["query"]
            })

        gathered: Dict[str, Any] = {}
        if gather_map:
            keys = list(gather_map.keys())
            values = await asyncio.gather(*gather_map.values())
            gathered = dict(zip(keys, values))

        metrics = resolved_metrics or gathered.get("metrics")
        history = gathered.get("history")
        
        # Update state
        return {
            **state,
            "customer_id": customer_id,
            "customer_metrics": metrics,
            "customer_history": history,
            "next_step": "synthesizer"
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
    - Structure: Enforce a "Hard vs. Soft" comparison format.
    - Data-Driven: Bridge SQL metrics with Vector sentiment.
    - Constraint: No generic "Top 5" lists.
    """
    logger.info("Synthesizer Node generating executive brief")
    logger.info(f"Input State Metrics: {state.get('customer_metrics')}")
    logger.info(f"Input State History: {state.get('customer_history')}")
    
    llm = _llm_full

    metrics = state.get("customer_metrics")
    history = state.get("customer_history")
    
    # Handle empty data scenarios
    if not metrics and not history:
        if state.get("customer_id") == "unknown":
            logger.info("Generating global synthesis for unknown customer")
            prompt = f"""
            The user asked a general sales question: "{state['query']}"
            
            Since no specific customer was identified, provide a high-level response based on general B2B sales best practices for churn reduction and sentiment analysis.
            
            Requirements:
            1. Acknowledge the general nature of the query.
            2. Provide 3 actionable tips for the Sales VP.
            3. Encode all apostrophes as ' in the final text.
            
            Return JSON format:
            {{
                "insights": ["General insight 1", "General insight 2"],
                "executive_brief": "Global sales strategy brief..."
            }}
            """
        else:
            logger.warning("No data available for synthesis; returning fallback brief.")
            return {
                **state,
                "insights": ["No customer data found."],
                "executive_brief": "Unable to generate a detailed brief as no customer metrics or history were found for this ID.",
                "next_step": "end"
            }
    else:
        metrics_str = json.dumps(metrics, indent=2)
        history_str = json.dumps(history, indent=2)
        
        if metrics and not history:
            logger.info("Generating Metrics-Only Brief")
            prompt = f"""
            Generate a Metrics-Only Executive Brief for Customer ID: {state['customer_id']}
            
            Hard Metrics (SQL):
            {metrics_str}
            
            Requirements:
            1. Focus exclusively on the provided SQL metrics (ACV, status, sector).
            2. Identify potential risks or opportunities based on these metrics alone.
            3. Strictly NO generic "Top 5" lists. Focus only on this customer.
            4. Encode all apostrophes as ' in the final text.
            
            Return JSON format:
            {{
                "insights": ["insight 1", "insight 2"],
                "executive_brief": "Full metrics-only brief text here..."
            }}
            """
        else:
            prompt = f"""
            Generate an Executive Brief for Customer ID: {state['customer_id']}
            
            Hard Metrics (SQL):
            {metrics_str}
            
            Soft Sentiment (Vector):
            {history_str}
            
            Requirements:
            1. Use a "Hard vs. Soft" comparison format.
            2. Bridge the SQL metrics (ACV, status) with the Vector sentiment (QBR transcripts).
            3. Strictly NO generic "Top 5" lists. Focus only on this customer.
            4. Identify specific churn risks or expansion opportunities.
            5. Encode all apostrophes as ' in the final text.
            
            Return JSON format:
            {{
                "insights": ["insight 1", "insight 2"],
                "executive_brief": "Full brief text here..."
            }}
            """
    
    try:
        data = _parse_llm_json((await llm.ainvoke([HumanMessage(content=prompt)])).content)

        return {
            **state,
            "insights": [encode_apostrophes(i) for i in data.get("insights", [])],
            "executive_brief": encode_apostrophes(data.get("executive_brief", "")),
            "next_step": "reflection"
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

async def generate_sales_insights(customer_id: str, query: str) -> Dict[str, Any]:
    """
    Async entry point for the Next.js API.
    Handles the prompt: "Generate an Executive Brief for Dodd-Holt comparing metrics to QBR sentiment."
    """
    logger.info(f"Starting insight generation for {customer_id}")
    
    initial_state: SalesAgentState = {
        "customer_id": customer_id,
        "query": query,
        "customer_metrics": None,
        "customer_history": None,
        "insights": None,
        "executive_brief": None,
        "next_step": "planner",
        "error": None
    }
    
    graph = build_sales_agent_graph()
    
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
