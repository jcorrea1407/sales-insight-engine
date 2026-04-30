#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Sales Insight Engine - FastAPI Server for LangGraph Backend
Phase 5: UI & Backend Integration

Exposes the LangGraph orchestration workflow via HTTP endpoints for the Next.js frontend.
All I/O operations enforce UTF-8 encoding compliance and ASCII-only string literals.
"""

import os
import sys
import json
import logging
import asyncio
import time
import traceback
import textwrap
from typing import Dict, List, Any, Optional, AsyncGenerator
from datetime import datetime, timezone, timedelta
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, HTTPException, BackgroundTasks, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse
from pydantic import BaseModel, Field
from sse_starlette.sse import EventSourceResponse
from dotenv import load_dotenv

try:
    import psutil
    _psutil_available = True
except ImportError:
    _psutil_available = False

# Load environment variables from .env file
load_dotenv()

# Add current directory to path for imports
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

# Import existing orchestration module
from orchestration import generate_sales_insights, SalesAgentState
from tools import get_customer_metrics, search_customer_history

try:
    from backend.notifications.notify_router import dispatch as notify_dispatch
    _notify_available = True
except ImportError as _notify_import_err:
    logger_boot = logging.getLogger("boot")
    logger_boot.warning("Notification services unavailable: %s", _notify_import_err)
    notify_dispatch = None  # type: ignore
    _notify_available = False

# Configure logging with UTF-8 encoding and detailed format
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - [%(filename)s:%(lineno)d] - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)

# Ensure UTF-8 encoding for all I/O operations
sys.stdout.reconfigure(encoding='utf-8') if hasattr(sys.stdout, 'reconfigure') else None

# ======================
# Enhanced cache with timeout and fallback support
# ======================
class AnalysisCache:
    """Enhanced in-memory cache for customer analysis results with TTL and timeout tracking."""
    
    def __init__(self, ttl_seconds: int = 300):  # 5 minutes default
        self.cache: Dict[str, Dict[str, Any]] = {}
        self.timestamps: Dict[str, float] = {}
        self.ttl = ttl_seconds
        self.timeout_tracker: Dict[str, float] = {}  # Track when we should retry after timeout
    
    def get(self, customer_id: str) -> Optional[Dict[str, Any]]:
        """Get cached analysis for customer if not expired."""
        if customer_id not in self.cache:
            return None
        
        # Check if we're in a timeout period for this customer
        timeout_until = self.timeout_tracker.get(customer_id)
        if timeout_until and datetime.now().timestamp() < timeout_until:
            logger.debug(f"Customer {customer_id} in timeout period, skipping cache")
            return None
        
        timestamp = self.timestamps.get(customer_id, 0)
        if (datetime.now().timestamp() - timestamp) > self.ttl:
            # Cache expired
            del self.cache[customer_id]
            del self.timestamps[customer_id]
            if customer_id in self.timeout_tracker:
                del self.timeout_tracker[customer_id]
            return None
        
        return self.cache[customer_id]
    
    def set(self, customer_id: str, analysis: Dict[str, Any]) -> None:
        """Cache analysis for customer."""
        self.cache[customer_id] = analysis
        self.timestamps[customer_id] = datetime.now().timestamp()
        # Clear any timeout when we successfully cache
        if customer_id in self.timeout_tracker:
            del self.timeout_tracker[customer_id]
    
    def set_timeout(self, customer_id: str, timeout_seconds: int = 60) -> None:
        """Set a timeout for this customer to prevent repeated failed attempts."""
        self.timeout_tracker[customer_id] = datetime.now().timestamp() + timeout_seconds
        logger.info(f"Set {timeout_seconds}s timeout for customer {customer_id} due to repeated failures")
    
    def clear(self) -> None:
        """Clear entire cache."""
        self.cache.clear()
        self.timestamps.clear()
        self.timeout_tracker.clear()

# Global cache instance
analysis_cache = AnalysisCache(ttl_seconds=300)  # 5 minutes

# Circuit breaker for OpenAI API
class OpenAICircuitBreaker:
    """Simple circuit breaker to prevent overwhelming OpenAI API during rate limits."""

    def __init__(self, failure_threshold: int = 5, reset_timeout: int = 30):
        self.failure_count = 0
        self.last_failure_time: Optional[datetime] = None
        self.failure_threshold = failure_threshold
        self.reset_timeout = reset_timeout
        self.is_open = False

    def record_failure(self):
        """Record an API failure."""
        self.failure_count += 1
        self.last_failure_time = datetime.now(timezone.utc)

        if self.failure_count >= self.failure_threshold:
            self.is_open = True
            logger.warning(f"OpenAI circuit breaker OPEN after {self.failure_count} failures")

    def record_success(self):
        """Record a successful API call."""
        self.failure_count = 0
        self.is_open = False

    def allow_request(self) -> bool:
        """Check if requests should be allowed."""
        if not self.is_open:
            return True

        if self.last_failure_time:
            elapsed = (datetime.now(timezone.utc) - self.last_failure_time).total_seconds()
            if elapsed > self.reset_timeout:
                self.is_open = False
                self.failure_count = 0
                logger.info("OpenAI circuit breaker CLOSED (reset timeout passed)")
                return True

        return False

openai_circuit_breaker = OpenAICircuitBreaker()

# ======================
# Pydantic Models
# ======================

class AgentQueryRequest(BaseModel):
    """Request model for agent queries."""
    query: str = Field(..., description="Natural language query for the sales agent")
    customer_id: Optional[str] = Field(None, description="Optional customer ID for targeted analysis")
    stream: bool = Field(True, description="Whether to stream results via SSE")

class ToolStatusUpdate(BaseModel):
    """Model for tool status updates during streaming."""
    name: str
    display_name: str = Field(..., alias="displayName")
    status: str  # "running", "complete", "error"
    timestamp: int
    
    model_config = {"populate_by_name": True}

class AgentMessage(BaseModel):
    """Model for streaming agent messages."""
    type: str  # "tool_status", "content", "error", "complete"
    tool_status: Optional[ToolStatusUpdate] = Field(None, alias="toolStatus")
    content: Optional[str] = None

    model_config = {"populate_by_name": True}


def _sse_frame(msg: AgentMessage) -> str:
    """Serialize an AgentMessage as a single SSE data frame."""
    return f"data: {msg.model_dump_json(by_alias=True)}\n\n"

class ProactiveInsightsRequest(BaseModel):
    """Request model for proactive insights generation."""
    limit: int = Field(5, ge=1, le=20, description="Number of high-risk customers to analyze")
    min_acv: Optional[int] = Field(100000, description="Minimum ACV threshold for analysis")
    max_sentiment: Optional[float] = Field(-0.3, description="Maximum sentiment score (negative = worse)")

class OutreachRequest(BaseModel):
    """Request model for outreach actions."""
    brief_id: str = Field(..., description="ID of the churn brief to share")
    channels: List[str] = Field(["slack", "email"], description="Channels to send outreach to")
    message: Optional[str] = Field(None, description="Custom message to include with the brief")

class NotifyRequest(BaseModel):
    """Request model for Phase 6.1 action-required notifications to account managers."""
    channel: str = Field(..., description="Delivery channel: 'email' or 'slack'")
    recipient: str = Field(..., description="Email address or Slack channel/user handle")
    message: str = Field(..., min_length=10, description="Action-required body text")
    subject: Optional[str] = Field(None, description="Email subject (ignored for Slack)")
    customer_id: Optional[str] = Field(None, description="Supabase customer UUID for logging")
    brief_snapshot: Optional[str] = Field(None, description="AI-synthesized brief text for the log")
    customer_context: Optional[Dict[str, Any]] = Field(
        None,
        description="Enrichment dict: customer_name, risk_score, acv, account_manager"
    )

# In-memory rate-limit store: maps client IP -> list of UNIX timestamps for the last 60s.
_rate_limit_store: Dict[str, List[float]] = {}
_RATE_LIMIT_MAX = 10
_RATE_LIMIT_WINDOW = 60.0

# ======================
# Application Lifespan
# ======================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application startup and shutdown."""
    logger.info("Starting Sales Insight Engine FastAPI server")
    logger.info(f"Python version: {sys.version}")
    logger.info(f"Working directory: {os.getcwd()}")

    required_vars = ['SUPABASE_URL', 'SUPABASE_KEY', 'OPENAI_API_KEY']
    missing_vars = [var for var in required_vars if not os.environ.get(var)]
    if missing_vars:
        logger.warning(f"Missing environment variables: {missing_vars}")
        logger.warning("Some features may not work correctly")

    asyncio.create_task(_prewarm_cache())

    yield

    # Close the shared async Supabase client to avoid ResourceWarning on shutdown
    try:
        from tools import _supabase as _sb_client
        if _sb_client is not None:
            await _sb_client.aclose()
            logger.info("Supabase async client closed")
    except Exception as exc:
        logger.warning(f"Could not close Supabase client on shutdown: {exc}")

    logger.info("Shutting down Sales Insight Engine FastAPI server")

# ======================
# FastAPI Application
# ======================

app = FastAPI(
    title="Sales Insight Engine API",
    description="Backend API for the Automated Sales Insight Engine (ASIE)",
    version="1.0.0",
    lifespan=lifespan
)

# Configure CORS for Next.js frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ======================
# Helper Functions
# ======================

async def simulate_tool_execution(customer_id: str, query: str) -> AsyncGenerator[AgentMessage, None]:
    """
    Simulate tool execution with status updates for streaming.
    
    In a production environment, this would integrate with the actual LangGraph
    workflow to provide real-time tool status updates.
    """
    # Determine which tools to simulate based on query
    query_lower = query.lower()
    tools_to_simulate = []
    
    # Routing logic similar to planner_node
    quantitative_keywords = {'metric', 'value', 'contract', 'status', 'revenue', 'acv', 'annual', 'sector'}
    qualitative_keywords = {'sentiment', 'issue', 'concern', 'feedback', 'complaint', 'ticket', 'transcript'}
    
    needs_metrics = any(keyword in query_lower for keyword in quantitative_keywords)
    needs_history = any(keyword in query_lower for keyword in qualitative_keywords)
    
    if not needs_metrics and not needs_history:
        needs_metrics = True
        needs_history = True
    
    if needs_metrics:
        tools_to_simulate.append({
            "name": "get_customer_metrics",
            "display_name": "Querying SQL Metrics"
        })
    
    if needs_history:
        tools_to_simulate.append({
            "name": "search_customer_history", 
            "display_name": "Searching Customer History"
        })
    
    tools_to_simulate.append({
        "name": "generate_insights",
        "display_name": "Generating Insights"
    })
    
    for tool in tools_to_simulate:
        yield AgentMessage(
            type="tool_status",
            toolStatus=ToolStatusUpdate(
                name=tool["name"],
                displayName=tool["display_name"],
                status="running",
                timestamp=int(datetime.now().timestamp() * 1000)
            )
        )
        # Hold the "running" state long enough for the frontend to render the animated chip
        await asyncio.sleep(0.9)
        yield AgentMessage(
            type="tool_status",
            toolStatus=ToolStatusUpdate(
                name=tool["name"],
                displayName=tool["display_name"],
                status="complete",
                timestamp=int(datetime.now().timestamp() * 1000)
            )
        )
        await asyncio.sleep(0.15)

async def stream_agent_response(customer_id: str, query: str) -> AsyncGenerator[str, None]:
    """
    Stream agent response with tool status updates and final content.

    This function integrates with the actual LangGraph workflow and streams
    the results back to the client via Server-Sent Events (SSE).
    """
    logger.info(f"[DEBUG] Starting stream_agent_response for customer_id={customer_id}, query='{query[:50]}...'")
    start_time = time.time()
    try:
        # First, stream tool status updates
        logger.info(f"[DEBUG] Simulating tool execution for {customer_id}")
        tool_count = 0
        async for message in simulate_tool_execution(customer_id, query):
            tool_count += 1
            logger.debug(f"[DEBUG] Streaming tool status {tool_count}: {message.type} {message.tool_status.name if message.tool_status else ''}")
            yield _sse_frame(message)
        
        logger.info(f"[DEBUG] Tool simulation complete, {tool_count} tools executed")
        
        # Then, execute the actual LangGraph workflow
        logger.info(f"Executing LangGraph workflow for customer {customer_id}, query: {query}")
        
        # Use the existing orchestration module
        # Fix: generate_sales_insights is async, must be awaited
        logger.info(f"[DEBUG] Calling generate_sales_insights with customer_id={customer_id}")
        result = await asyncio.wait_for(
            generate_sales_insights(
                customer_id=customer_id or "unknown",
                query=query
            ),
            timeout=100.0
        )
        elapsed = time.time() - start_time
        logger.info(f"[DEBUG] generate_sales_insights completed in {elapsed:.2f}s, result keys: {list(result.keys()) if result else 'None'}")
        
        # Surface graph-level errors before streaming content
        if result.get('error') and not result.get('executive_brief'):
            logger.warning(f"[DEBUG] Graph returned error with no brief: {result['error']}")
            yield _sse_frame(AgentMessage(type="error", content=result['error']))
            yield _sse_frame(AgentMessage(type="complete"))
            return

        # Stream the executive brief in chunks
        if result.get('executive_brief'):
            brief = result['executive_brief']
            words = brief.split()
            logger.info(f"[DEBUG] Streaming executive brief, {len(words)} words, {len(brief)} chars")
            
            for i in range(0, len(words), 3):
                chunk = " ".join(words[i:i+3]) + " "
                yield _sse_frame(AgentMessage(type="content", content=chunk))
                await asyncio.sleep(0.05)

        # Send insights if available
        if result.get('insights'):
            insights_text = "\n".join([f"* {insight}" for insight in result['insights']])
            logger.info(f"[DEBUG] Streaming {len(result['insights'])} insights")
            yield _sse_frame(AgentMessage(type="content", content=f"\n\n**Key Insights:**\n{insights_text}"))

        # Send completion signal
        logger.info(f"[DEBUG] Sending completion signal")
        yield _sse_frame(AgentMessage(type="complete"))

    except asyncio.TimeoutError as e:
        elapsed = time.time() - start_time
        logger.error(f"[DEBUG] Timeout in stream_agent_response after {elapsed:.1f}s: {e}")
        yield _sse_frame(AgentMessage(type="error", content=f"Agent analysis timed out after {elapsed:.0f}s. The OpenAI API may be under load — try again in a moment."))
        yield _sse_frame(AgentMessage(type="complete"))
    except Exception as e:
        elapsed = time.time() - start_time
        logger.error(f"Error in agent workflow after {elapsed:.1f}s: {type(e).__name__}: {e}")
        logger.error(f"[DEBUG] Traceback: {traceback.format_exc()[:500]}")
        yield _sse_frame(AgentMessage(type="error", content=f"Agent error: {str(e)}"))
        yield _sse_frame(AgentMessage(type="complete"))

# ======================
# API Endpoints
# ======================

@app.get("/")
async def root():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "service": "Sales Insight Engine API",
        "version": "1.0.0",
        "timestamp": datetime.now().isoformat()
    }

@app.get("/health")
async def health_check():
    """Detailed health check with dependency verification."""
    health_status = {
        "status": "healthy",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "dependencies": {}
    }

    try:
        from tools import get_supabase
        client = await get_supabase()
        await client.table("customers").select("count", count="exact").limit(1).execute()
        health_status["dependencies"]["supabase"] = "connected"
    except Exception as e:
        health_status["dependencies"]["supabase"] = f"error: {str(e)}"

    health_status["dependencies"]["openai"] = (
        "configured" if os.environ.get("OPENAI_API_KEY") else "missing"
    )

    return health_status

@app.post("/api/agent/query")
async def agent_query(request: AgentQueryRequest):
    """
    Execute a sales agent query and stream results.
    
    This endpoint processes natural language queries about customers,
    churn risk, sentiment, etc., and returns synthesized insights
    via Server-Sent Events (SSE).
    """
    logger.info(f"Agent query received: {request.query[:50]}...")
    
    if not request.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty")
    
    # Use default customer if not specified
    customer_id = request.customer_id or "unknown"
    
    if request.stream:
        # Use StreamingResponse — stream_agent_response already emits "data: ...\n\n" frames.
        # EventSourceResponse would double-prefix every frame to "data: data: ...\n\n".
        return StreamingResponse(
            stream_agent_response(customer_id, request.query),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no"
            }
        )
    else:
        # Return synchronous response (for debugging)
        # Fix: generate_sales_insights is async, must be awaited
        result = await generate_sales_insights(
            customer_id=customer_id,
            query=request.query
        )
        return result

@app.get("/api/customers")
async def get_customers(
    status: Optional[str] = None,
    limit: int = 20,
    offset: int = 0
):
    """Get list of customers with optional filtering."""
    try:
        from tools import get_supabase
        client = await get_supabase()

        query = client.table("customers").select("*")
        if status:
            query = query.eq("status", status)
        query = query.order("annual_contract_value", desc=True).range(offset, offset + limit - 1)

        response = await query.execute()

        customers = []
        for customer in response.data:
            for key, value in customer.items():
                if isinstance(value, str):
                    customer[key] = value.encode("utf-8", errors="ignore").decode("utf-8")
            customers.append(customer)

        return {"customers": customers, "total": len(customers), "limit": limit, "offset": offset}

    except Exception as e:
        logger.error(f"Error fetching customers: {e}")
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")

async def _analyze_single_customer(
    customer: Dict[str, Any],
    use_cache: bool,
    per_customer_timeout: float,
) -> Dict[str, Any]:
    """
    Analyze one customer and return { result, source, customer }.
    Always returns a brief — falls back to rule-based analysis on any failure.
    Designed to be run concurrently via asyncio.gather().
    """
    customer_id = customer["id"]
    customer_name = customer.get("name", "customer")
    acv = customer.get("annual_contract_value", 0)
    query = f"Assess churn risk for {customer_name} with ACV ${acv:,}"

    if use_cache:
        cached = analysis_cache.get(customer_id)
        if cached:
            logger.info("Cache hit for %s", customer_name)
            return {"result": cached, "source": "cache", "customer": customer}

    if openai_circuit_breaker.is_open:
        logger.warning("Circuit breaker open, using fallback for %s", customer_name)
        return {
            "result": _generate_fallback_analysis(customer, query),
            "source": "fallback_circuit_open",
            "customer": customer,
        }

    try:
        result = await asyncio.wait_for(
            generate_sales_insights(customer_id=customer_id, query=query),
            timeout=per_customer_timeout,
        )
        if result and not result.get("error"):
            analysis_cache.set(customer_id, result)
            openai_circuit_breaker.record_success()
            logger.info("Live analysis complete for %s", customer_name)
            return {"result": result, "source": "live_analysis", "customer": customer}

        logger.warning("Analysis returned error for %s: %s", customer_name, result.get("error"))
        openai_circuit_breaker.record_failure()
        analysis_cache.set_timeout(customer_id, timeout_seconds=60)
        return {
            "result": _generate_fallback_analysis(customer, query),
            "source": "fallback_analysis_failed",
            "customer": customer,
        }
    except asyncio.TimeoutError:
        logger.warning("Analysis timeout for %s after %.0fs", customer_name, per_customer_timeout)
        openai_circuit_breaker.record_failure()
        analysis_cache.set_timeout(customer_id, timeout_seconds=60)
        return {
            "result": _generate_fallback_analysis(customer, query),
            "source": "fallback_timeout",
            "customer": customer,
        }
    except Exception as exc:
        logger.error("Analysis error for %s: %s", customer_name, exc)
        openai_circuit_breaker.record_failure()
        analysis_cache.set_timeout(customer_id, timeout_seconds=60)
        return {
            "result": _generate_fallback_analysis(customer, query),
            "source": f"fallback_error_{type(exc).__name__}",
            "customer": customer,
        }


async def _prewarm_cache() -> None:
    """Background task: populate the analysis cache on server startup so the first
    browser request hits warm data instead of cold LLM calls."""
    await asyncio.sleep(3)  # let uvicorn finish binding before issuing DB calls
    try:
        logger.info("Pre-warming churn analysis cache...")
        await get_proactive_insights(limit=5, use_cache=False)
        logger.info("Cache pre-warm complete")
    except Exception as exc:
        logger.warning("Cache pre-warm failed (non-fatal): %s", exc)


@app.get("/api/churn-risk/proactive")
async def get_proactive_insights(
    limit: int = 5,
    min_acv: int = 100000,
    max_sentiment: float = -0.3,
    use_cache: bool = True,
    timeout_seconds: int = 120
):
    """
    Generate proactive insights for high-risk customers with timeout and fallback support.
    
    This endpoint identifies customers with high ACV and low sentiment,
    then runs the agent analysis on them to generate churn risk briefs.
    Implements timeout protection and graceful fallback to mock data.
    """
    logger.info(f"START get_proactive_insights - limit={limit}, timeout={timeout_seconds}s, use_cache={use_cache}")
    
    start_time = datetime.now()
    step_timings = {}
    
    try:
        from supabase import create_client
        
        # Step 1: Check environment variables
        step_start = datetime.now()
        supabase_url = os.environ.get("SUPABASE_URL")
        supabase_key = os.environ.get("SUPABASE_KEY")
        
        if not supabase_url or not supabase_key:
            logger.warning("Supabase credentials not configured, using mock data fallback")
            from lib.mock_data import getAtRiskBriefs
            briefs = getAtRiskBriefs(limit)
            step_timings["env_check"] = (datetime.now() - step_start).total_seconds()
            logger.info(f"TIMINGS: {step_timings}")
            return {
                "briefs": briefs,
                "generated_at": datetime.now().isoformat(),
                "source": "mock_data_fallback",
                "warning": "Supabase credentials not configured",
                "timings": step_timings
            }
        
        step_timings["env_check"] = (datetime.now() - step_start).total_seconds()
        
        # Step 2: Create Supabase client
        step_start = datetime.now()
        client = create_client(supabase_url, supabase_key)
        step_timings["client_init"] = (datetime.now() - step_start).total_seconds()
        
        # Step 3: Query customers
        step_start = datetime.now()
        logger.info(f"Querying at-risk customers with ACV >= ${min_acv:,}")
        customers_response = client.table("customers") \
            .select("*") \
            .eq("status", "at_risk") \
            .gte("annual_contract_value", min_acv) \
            .order("annual_contract_value", desc=True) \
            .limit(limit) \
            .execute()
        step_timings["customer_query"] = (datetime.now() - step_start).total_seconds()
        logger.info(f"Found {len(customers_response.data)} at-risk customers")
        
        # Run all customer analyses concurrently — total time = slowest single customer.
        logger.info("Running %d customer analyses in parallel", len(customers_response.data))
        outcomes = await asyncio.gather(*[
            _analyze_single_customer(c, use_cache, per_customer_timeout=25.0)
            for c in customers_response.data
        ])

        successful_analyses = sum(1 for o in outcomes if o["source"] == "live_analysis")
        cached_analyses     = sum(1 for o in outcomes if o["source"] == "cache")
        failed_analyses     = len(outcomes) - successful_analyses - cached_analyses

        briefs = []
        for outcome in outcomes:
            result   = outcome["result"]
            customer = outcome["customer"]
            source   = outcome["source"]

            history = result.get("customer_history") or []
            sentiment_trend = [
                {
                    "date": item["created_at"][:10],
                    "sentiment": round((item["sentiment_score"] / 5.0) * 2 - 1, 3),
                }
                for item in history
                if item.get("created_at") and item.get("sentiment_score") is not None
            ]

            briefs.append({
                "customerId": customer["id"],
                "customer": _map_customer_to_frontend(customer),
                "riskScore": _calculate_risk_score(customer, result),
                "synthesizedBrief": result.get("executive_brief", "Analysis incomplete"),
                "triggers": result.get("insights", []),
                "recommendation": _generate_recommendation(result),
                "sentimentTrend": sentiment_trend,
                "lastUpdated": datetime.now().isoformat(),
                "source": source,
            })

        if not briefs:
            from lib.mock_data import getAtRiskBriefs
            briefs = getAtRiskBriefs(limit)
            logger.warning("No briefs generated, using mock data as final fallback")
        
        total_time = (datetime.now() - start_time).total_seconds()
        
        return {
            "briefs": briefs,
            "generated_at": datetime.now().isoformat(),
            "total_customers_analyzed": len(briefs),
            "successful_analyses": successful_analyses,
            "cached_analyses": cached_analyses,
            "failed_analyses": failed_analyses,
            "total_time_seconds": round(total_time, 2),
            "source": "enhanced_analysis",
            "circuit_breaker_state": "open" if openai_circuit_breaker.is_open else "closed"
        }
        
    except Exception as e:
        logger.error(f"Error generating proactive insights: {e}")
        
        # Final fallback to mock data
        try:
            from lib.mock_data import getAtRiskBriefs
            briefs = getAtRiskBriefs(limit)
            
            return {
                "briefs": briefs,
                "generated_at": datetime.now().isoformat(),
                "source": "mock_data_error_fallback",
                "error": str(e),
                "warning": "Fell back to mock data due to system error"
            }
        except Exception as mock_error:
            # Ultimate fallback - empty response
            return {
                "briefs": [],
                "generated_at": datetime.now().isoformat(),
                "source": "empty_fallback",
                "error": f"System error: {e}, Mock fallback also failed: {mock_error}"
            }

@app.post("/api/outreach/send")
async def send_outreach(request: OutreachRequest):
    """
    Send synthesized briefs to external channels (Slack, Email).
    
    This endpoint handles the outreach modal actions from the frontend,
    sending churn risk briefs to configured webhooks.
    """
    logger.info(f"Sending outreach for brief {request.brief_id} to channels: {request.channels}")
    
    # In production, this would integrate with actual Slack/Email APIs
    # For now, we'll simulate the response
    
    results = {}
    
    for channel in request.channels:
        if channel == "slack":
            # Simulate Slack webhook
            results["slack"] = {
                "success": True,
                "message_id": f"slack_{datetime.now().timestamp()}",
                "channel": "#sales-alerts",
                "timestamp": datetime.now().isoformat()
            }
        elif channel == "email":
            # Simulate email sending
            results["email"] = {
                "success": True,
                "message_id": f"email_{datetime.now().timestamp()}",
                "recipients": ["sales-vp@company.com", "account-manager@company.com"],
                "timestamp": datetime.now().isoformat()
            }
        else:
            results[channel] = {
                "success": False,
                "error": f"Unsupported channel: {channel}"
            }
    
    return {
        "outreach_id": f"outreach_{datetime.now().timestamp()}",
        "brief_id": request.brief_id,
        "channels": request.channels,
        "results": results,
        "sent_at": datetime.now().isoformat()
    }

@app.post("/api/notify")
async def send_notification(request: NotifyRequest, http_request: Request):
    """
    Phase 6.1 - Send an action-required notification to an account manager.

    Dispatches via email (Resend/SMTP) or Slack (Incoming Webhook/Bot Token),
    then persists a record to the outreach_log table.
    Rate-limited to 10 requests per minute per client IP.
    """
    client_ip = http_request.client.host if http_request.client else "unknown"

    # Rate limiting
    now = time.time()
    window_start = now - _RATE_LIMIT_WINDOW
    timestamps = [t for t in _rate_limit_store.get(client_ip, []) if t > window_start]
    if len(timestamps) >= _RATE_LIMIT_MAX:
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded. Max {_RATE_LIMIT_MAX} notifications per {int(_RATE_LIMIT_WINDOW)}s."
        )
    timestamps.append(now)
    _rate_limit_store[client_ip] = timestamps

    if not _notify_available:
        raise HTTPException(status_code=503, detail="Notification services not loaded.")

    result = notify_dispatch(
        channel=request.channel,
        recipient=request.recipient,
        message=request.message,
        subject=request.subject,
        customer_context=request.customer_context,
    )

    if result.get("success"):
        try:
            from tools import get_supabase
            supabase = await get_supabase()
            await supabase.table("outreach_log").insert({
                "customer_id": request.customer_id,
                "account_manager_email": request.recipient,
                "channel": request.channel,
                "brief_snapshot": request.brief_snapshot,
                "message_id": result.get("message_id"),
                "success": True,
            }).execute()
        except Exception as log_exc:
            logger.warning("outreach_log insert failed (non-fatal): %s", log_exc)

    return {
        "success": result.get("success", False),
        "message_id": result.get("message_id"),
        "channel": request.channel,
        "recipient": request.recipient,
        "sent_at": result.get("timestamp"),
        "error": result.get("error"),
    }

@app.get("/api/notify/history")
async def get_notify_history(limit: int = 20):
    """
    Phase 6.2 - Return recent outreach_log entries for the Outreach History panel.
    Joins with customers to include the customer name alongside each log entry.
    """
    try:
        from tools import get_supabase
        supabase = await get_supabase()
        response = await (
            supabase.table("outreach_log")
            .select("*, customers(name)")
            .order("sent_at", desc=True)
            .limit(limit)
            .execute()
        )
        entries = []
        for row in (response.data or []):
            customer_info = row.get("customers") or {}
            entries.append({
                "id": row.get("id"),
                "customer_id": row.get("customer_id"),
                "customer_name": customer_info.get("name") if isinstance(customer_info, dict) else None,
                "account_manager_email": row.get("account_manager_email", ""),
                "channel": row.get("channel", ""),
                "sent_at": row.get("sent_at", ""),
                "message_id": row.get("message_id"),
                "success": row.get("success", True),
            })
        return {"entries": entries, "total": len(entries)}
    except Exception as exc:
        logger.warning("outreach_log history fetch failed: %s", exc)
        return {"entries": [], "total": 0}

# ======================
# Utility Functions
# ======================

_STATUS_MAP = {"active": "Healthy", "at_risk": "At Risk", "churned": "Churned"}
_DEFAULT_AM_EMAIL = os.getenv("DEFAULT_AM_EMAIL", "")

def _map_customer_to_frontend(row: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize a raw Supabase customer row to the frontend Customer interface shape.
    Schema columns: id, name, annual_contract_value, status, sector, created_at
    """
    created_at = row.get("created_at", "")
    # Estimate annual contract end date as 365 days after creation
    contract_end_date = ""
    if created_at:
        try:
            created_dt = datetime.fromisoformat(created_at.replace("Z", "+00:00").replace("+00:00+00:00", "+00:00"))
            contract_end_date = (created_dt + timedelta(days=365)).strftime("%Y-%m-%d")
        except Exception:
            pass

    return {
        "id": row.get("id", ""),
        "name": row.get("name", ""),
        "acv": row.get("annual_contract_value", 0),
        "status": _STATUS_MAP.get(row.get("status", ""), "Healthy"),
        "industry": row.get("sector", row.get("industry", "")),
        "lastContactDate": created_at[:10] if created_at else "",
        "contractEndDate": contract_end_date,
        "accountManager": {"name": "Sales VP", "email": _DEFAULT_AM_EMAIL},
    }


def _calculate_risk_score(customer: Dict[str, Any], analysis_result: Dict[str, Any]) -> int:
    """Calculate a risk score from available schema columns and analysis insights.
    Schema has: status, annual_contract_value, created_at (no contract_end_date).
    """
    status = customer.get("status", "")
    acv = customer.get("annual_contract_value", 0)

    if status == "churned":
        return 100

    # Base by status
    base_score = 80 if status == "at_risk" else 50

    # ACV tier: higher ACV = higher business risk
    if acv >= 150000:
        base_score += 10
    elif acv >= 75000:
        base_score += 5

    # Insight density from agent analysis: more triggers = higher risk
    insights = analysis_result.get("insights") or []
    if len(insights) >= 5:
        base_score += 8
    elif len(insights) >= 3:
        base_score += 4

    return min(100, base_score)

def _generate_fallback_analysis(customer: Dict[str, Any], query: str) -> Dict[str, Any]:
    """Generate a fallback analysis when OpenAI API is unavailable or times out."""
    customer_name = customer.get('name', 'customer')
    acv = customer.get('annual_contract_value', 0)
    status = customer.get('status', 'unknown')
    industry = customer.get('industry', 'unknown')
    
    # Simple rule-based fallback analysis
    risk_factors = []
    
    if status == 'at_risk':
        risk_factors.append(f"Customer marked as 'at risk' in CRM")
    
    if acv > 200000:
        risk_factors.append(f"High ACV (${acv:,}) increases business impact of churn")
    
    # Generate simple insights
    insights = [
        f"{customer_name} is flagged as {status} with ${acv:,} annual contract value",
        f"Industry: {industry}",
        f"Risk factors: {', '.join(risk_factors) if risk_factors else 'No specific risk factors identified'}"
    ]
    
    insight_lines = "\n".join(f"- {insight}" for insight in insights)
    executive_brief = textwrap.dedent(f"""\
        **FALLBACK ANALYSIS** (OpenAI API unavailable)

        **Customer:** {customer_name}
        **Status:** {status}
        **Annual Contract Value:** ${acv:,}
        **Industry:** {industry}

        This analysis was generated using fallback rules because the AI analysis system is currently
        experiencing high load or rate limits. For the most accurate assessment, please retry in a few minutes.

        **Based on available data:**
        {insight_lines}

        **Recommended Action:**
        Schedule a check-in call with the account manager to assess current sentiment and address any concerns.
    """)

    return {
        "executive_brief": executive_brief.strip(),
        "insights": insights,
        "customer_id": customer.get('id', 'unknown'),
        "query": query,
        "error": "Fallback analysis used due to system constraints",
        "source": "fallback_rules"
    }

def _generate_recommendation(analysis_result: Dict[str, Any]) -> str:
    """Generate a recommendation based on analysis results."""
    insights = analysis_result.get("insights", [])
    
    if not insights:
        return "Schedule a check-in call to understand customer needs."
    
    # Check if this is a fallback analysis
    if analysis_result.get('source') == 'fallback_rules':
        return "Schedule immediate check-in (analysis based on limited data)"
    
    # Simple recommendation logic
    if any("sentiment" in insight.lower() for insight in insights):
        return "Address sentiment concerns with proactive communication and value demonstration."
    elif any("contract" in insight.lower() for insight in insights):
        return "Initiate renewal discussions with added value propositions."
    elif any("technical" in insight.lower() or "bug" in insight.lower() for insight in insights):
        return "Escalate technical issues to engineering and provide regular updates."
    else:
        return "Schedule executive business review to align on strategic goals."

# ======================
# Diagnostic Endpoints
# ======================

@app.get("/api/diagnostics/churn-risk")
async def get_churn_risk_diagnostics():
    """
    Diagnostic endpoint to help identify why churn risk feed times out.
    Returns system status, cache info, and recent timeout events.
    """
    import threading

    system_info: Dict[str, Any] = {
        "python_version": sys.version,
        "platform": sys.platform,
        "process_id": os.getpid(),
    }
    if _psutil_available:
        system_info["cpu_percent"] = psutil.cpu_percent(interval=0.1)
        system_info["memory_percent"] = psutil.virtual_memory().percent
    else:
        system_info["psutil"] = "not installed"

    try:
        system_info["thread_count"] = threading.active_count()
    except Exception:
        system_info["thread_count"] = "unknown"

    last_failure_iso = (
        openai_circuit_breaker.last_failure_time.isoformat()
        if openai_circuit_breaker.last_failure_time else None
    )

    diagnostics: Dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "system": system_info,
        "cache": {
            "size": len(analysis_cache.cache),
            "timeout_trackers": len(analysis_cache.timeout_tracker),
        },
        "circuit_breaker": {
            "state": "open" if openai_circuit_breaker.is_open else "closed",
            "failure_count": openai_circuit_breaker.failure_count,
            "last_failure_time": last_failure_iso,
        },
        "environment": {
            "supabase_url_configured": bool(os.environ.get("SUPABASE_URL")),
            "openai_key_configured": bool(os.environ.get("OPENAI_API_KEY")),
            "python_backend_url": os.environ.get("PYTHON_BACKEND_URL", "http://localhost:8000"),
        },
        "recommendations": [],
    }

    if not os.environ.get("OPENAI_API_KEY"):
        diagnostics["recommendations"].append("OPENAI_API_KEY environment variable not set")
    if openai_circuit_breaker.is_open:
        diagnostics["recommendations"].append("OpenAI circuit breaker is OPEN - API calls are being blocked")
    if len(analysis_cache.timeout_tracker) > 0:
        diagnostics["recommendations"].append(
            f"{len(analysis_cache.timeout_tracker)} customers in timeout state"
        )

    return diagnostics

@app.get("/api/diagnostics/timeout-test")
async def timeout_test(delay: int = 5):
    """
    Test endpoint to simulate delays and verify timeout handling.
    Useful for testing frontend timeout behavior.
    """
    import asyncio
    logger.info(f"Timeout test started with {delay}s delay")
    
    if delay > 30:
        raise HTTPException(status_code=400, detail="Delay cannot exceed 30 seconds")
    
    await asyncio.sleep(delay)
    
    return {
        "message": f"Successfully waited {delay} seconds",
        "timestamp": datetime.now().isoformat(),
        "test_completed": True
    }

@app.post("/api/reset")
async def reset_system():
    """
    Reset circuit breaker and cache to ensure fresh data is fetched.
    """
    analysis_cache.clear()
    openai_circuit_breaker.failure_count = 0
    openai_circuit_breaker.is_open = False
    openai_circuit_breaker.last_failure_time = None
    logger.info("System reset: cache cleared, circuit breaker reset")
    
    return {
        "status": "reset",
        "timestamp": datetime.now().isoformat(),
        "cache_size": 0,
        "circuit_breaker_state": "closed",
        "failure_count": 0
    }

# ======================
# Main Execution
# ======================

if __name__ == "__main__":
    """Run the FastAPI server with uvicorn."""
    port = int(os.environ.get("PORT", 8000))
    host = os.environ.get("HOST", "0.0.0.0")
    
    logger.info(f"Starting server on {host}:{port}")
    
    uvicorn.run(
        "server:app",
        host=host,
        port=port,
        reload=True,
        log_level="info"
    )
