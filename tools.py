# Uses skill: asie-backend
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Sales Insight Engine - Agent Tools Module
Implements tools for the LangGraph agent to query customer data and perform vector similarity searches.
All I/O operations enforce UTF-8 encoding compliance and ASCII-only string literals.
"""

import os
import sys
import json
import logging
import asyncio
import uuid
import random
import hashlib
from typing import Dict, List, Any, Optional, Union
from datetime import datetime
from dotenv import load_dotenv

from langchain.tools import tool
from supabase import acreate_client, AsyncClient
from tenacity import retry, stop_after_attempt, wait_exponential

# Load environment variables from .env file
load_dotenv()

# Configure logging with UTF-8 encoding
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)

# Ensure UTF-8 encoding for all I/O operations
sys.stdout.reconfigure(encoding='utf-8') if hasattr(sys.stdout, 'reconfigure') else None

def encode_apostrophes(text: str) -> str:
    """
    Encode apostrophes as ' to comply with PLAN.md encoding rules.
    
    Args:
        text (str): Input text containing apostrophes
        
    Returns:
        str: Text with apostrophes encoded as '
    """
    if not isinstance(text, str):
        return text
    return text.replace("'", "'")

# Initialize Supabase client with retry logic
@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    reraise=True
)
async def get_supabase_client() -> AsyncClient:
    """Initialize Supabase client with UTF-8 encoding compliance and error handling."""
    try:
        supabase_url = os.environ.get("SUPABASE_URL")
        supabase_key = os.environ.get("SUPABASE_KEY")
        
        if not supabase_url or not supabase_key:
            raise ValueError(
                "SUPABASE_URL and SUPABASE_KEY must be set in environment variables or .env file"
            )
        
        # Validate URL format
        if not supabase_url.startswith("https://"):
            logger.warning(f"SUPABASE_URL should start with https:// (got: {supabase_url[:20]}...)")
        
        # Create client
        client = await acreate_client(supabase_url, supabase_key)
        logger.info("Supabase client initialized successfully")
        return client
    except Exception as e:
        logger.error(f"Error initializing Supabase client: {e}")
        raise

# Global Supabase client instance (initialized lazily)
_supabase: Optional[AsyncClient] = None

async def get_supabase() -> AsyncClient:
    """Get or initialize the global Supabase client, reconnecting after failures."""
    global _supabase
    if _supabase is None:
        _supabase = await get_supabase_client()
    return _supabase


def _reset_supabase_client() -> None:
    """Force re-initialisation of the global client on the next call."""
    global _supabase
    _supabase = None

@tool
async def get_customer_metrics(customer_id: str) -> Dict[str, Any]:
    """
    Fetches hard metrics (contract value, status, sector) from the customers table for a specific customer.
    
    This tool retrieves structured business data about a customer including:
    - Annual contract value (ACV)
    - Current status (active, at_risk, churned)
    - Business sector
    - Customer name and creation date
    
    Use this tool when you need quantitative business metrics or customer demographic information.
    Do NOT use this tool for sentiment analysis, support ticket content, or meeting transcripts.
    
    Args:
        customer_id (str): The unique identifier of the customer (UUID or Name).
        
    Returns:
        Dict[str, Any]: Customer metrics including:
            - id: Customer identifier
            - name: Company name
            - sector: Business sector (Retail, FinTech, etc.)
            - annual_contract_value: Annual contract value in USD
            - status: Current status (active, at_risk, churned)
            - created_at: Account creation timestamp
            
    Raises:
        ValueError: If customer_id is empty or invalid
        RuntimeError: If database query fails or customer not found
    
    Example:
        >>> await get_customer_metrics("123")
        {
            "id": "123",
            "name": "Acme Corp",
            "sector": "Retail",
            "annual_contract_value": 150000,
            "status": "at_risk",
            "created_at": "2024-01-15T10:30:00Z"
        }
    """
    # Input validation with UTF-8 safe encoding
    if not customer_id or not isinstance(customer_id, str):
        raise ValueError("customer_id must be a non-empty string")
    
    customer_id = customer_id.strip()
    if not customer_id:
        raise ValueError("customer_id cannot be empty or whitespace")
    
    logger.info(f"Fetching customer metrics for: {customer_id}")
    
    try:
        supabase = await get_supabase()
        
        # Name Resolution Logic: Check if customer_id is a UUID
        is_uuid = False
        try:
            uuid.UUID(customer_id)
            is_uuid = True
        except ValueError:
            is_uuid = False
            
        # Execute query with error handling
        query = supabase.table("customers").select("*")
        
        if is_uuid:
            response = await query.eq("id", customer_id).execute()
        else:
            # If not a UUID, treat as a name
            response = await query.eq("name", customer_id).execute()
        
        if not response.data or len(response.data) == 0:
            raise RuntimeError(f"Customer '{customer_id}' not found in database")
        
        # Take the first result
        customer_data = response.data[0]
        
        # Ensure all string fields are UTF-8 encoded and apostrophes are encoded
        for key, value in customer_data.items():
            if isinstance(value, str):
                # Ensure proper UTF-8 encoding
                encoded_value = value.encode("utf-8", errors="ignore").decode("utf-8")
                # Encode apostrophes as ' per PLAN.md rules
                customer_data[key] = encode_apostrophes(encoded_value)
        
        logger.info(f"Successfully retrieved metrics for customer: {customer_data.get('name', 'Unknown')}")
        return customer_data
        
    except Exception as e:
        if isinstance(e, RuntimeError):
            raise
        logger.error(f"Error fetching customer metrics for {customer_id}: {e}")
        _reset_supabase_client()
        raise RuntimeError(f"Database query failed: {str(e)}")

@tool
async def search_customer_history(customer_id: str, query: str, similarity_threshold: float = 0.7) -> List[Dict[str, Any]]:
    """
    Searches soft data (support tickets, meeting transcripts) using vector similarity search.
    
    This tool performs semantic search across unstructured customer data to find relevant
    support tickets and meeting transcripts based on the query's meaning. It uses pgvector
    embeddings and cosine similarity to identify the most relevant historical interactions.
    
    Use this tool when you need to understand customer sentiment, identify recurring issues,
    or analyze qualitative feedback. This is ideal for churn risk assessment and sentiment analysis.
    
    Args:
        customer_id (str): The unique identifier of the customer (UUID or integer string).
        query (str): Natural language query describing what to search for (e.g., "pricing concerns",
                    "technical issues", "competitor mentions").
        similarity_threshold (float, optional): Minimum similarity score (0.0 to 1.0). Defaults to 0.7.
        
    Returns:
        List[Dict[str, Any]]: List of matching records with metadata, each containing:
            - id: Record identifier
            - customer_id: Customer ID
            - content: Text content (support ticket or transcript)
            - sentiment_score: Numeric sentiment score (1-5, where 1=negative, 5=positive)
            - similarity: Cosine similarity score (0.0 to 1.0)
            - source_type: Either "support_ticket" or "meeting_transcript"
            - created_at: Record creation timestamp
            
    Raises:
        ValueError: If customer_id or query is empty/invalid, or threshold out of range
        RuntimeError: If vector search RPC fails or returns no results
    
    Example:
        >>> await search_customer_history("123", "pricing concerns")
        [
            {
                "id": "456",
                "customer_id": "123",
                "content": "Customer expressed concerns about pricing increases...",
                "sentiment_score": 2,
                "similarity": 0.85,
                "source_type": "support_ticket",
                "created_at": "2024-03-10T14:30:00Z"
            }
        ]
    """
    # Input validation with UTF-8 safe encoding
    if not customer_id or not isinstance(customer_id, str):
        raise ValueError("customer_id must be a non-empty string")
    
    if not query or not isinstance(query, str):
        raise ValueError("query must be a non-empty string")
    
    customer_id = customer_id.strip()
    query = query.strip()
    
    if not customer_id:
        raise ValueError("customer_id cannot be empty or whitespace")
    
    if not query:
        raise ValueError("query cannot be empty or whitespace")
    
    if not 0.0 <= similarity_threshold <= 1.0:
        raise ValueError("similarity_threshold must be between 0.0 and 1.0")
    
    logger.info(f"Searching customer history for ID: {customer_id}, query: '{query[:50]}...'")
    
    try:
        supabase = await get_supabase()
        
        # Note: In a production environment, you would generate an embedding for the query
        # using OpenAI's text-embedding-ada-002 or similar model.
        # For this implementation, we assume the RPC function accepts raw text and handles embedding internally.
        
        # Call the Supabase RPC function for combined vector similarity search
        # Using search_customer_context which searches both support_tickets and meeting_transcripts
        # Note: This RPC accepts query_embedding, similarity_threshold, match_count, and p_customer_id
        # Generate embedding using OpenAI API
        query_embedding = await _generate_embedding(query)
        
        rpc_params = {
            "query_embedding": query_embedding,
            "similarity_threshold": similarity_threshold,
            "match_count": 10
        }
        
        # Add customer_id filter if provided and not 'unknown'
        if customer_id and customer_id != "unknown":
            rpc_params["p_customer_id"] = customer_id

        response = await supabase.rpc(
            "search_customer_context",
            rpc_params
        ).execute()
        
        if not response.data:
            # Fallback to combined search if specific RPC not available or no results
            logger.warning(f"search_customer_context RPC returned no data for customer {customer_id}, using fallback search")
            return await _fallback_similarity_search(customer_id, query, similarity_threshold)
        
        # Process and validate results
        results = []
        for item in response.data:
            # Ensure UTF-8 encoding for all text fields and encode apostrophes
            if isinstance(item, dict):
                for key, value in item.items():
                    if isinstance(value, str):
                        # Ensure proper UTF-8 encoding
                        encoded_value = value.encode("utf-8", errors="ignore").decode("utf-8")
                        # Encode apostrophes as ' per PLAN.md rules
                        item[key] = encode_apostrophes(encoded_value)
                
                # The RPC now handles filtering by customer_id, but we keep a safety check
                # if p_customer_id was passed. If customer_id is 'unknown', we accept all.
                if customer_id == "unknown" or str(item.get("customer_id")) == customer_id:
                    results.append(item)
        
        if not results:
            logger.info(f"No matching documents found for customer {customer_id} with query: '{query}'")
            return []
        
        logger.info(f"Found {len(results)} matching documents for customer {customer_id}")
        return results
        
    except Exception as e:
        logger.error(f"Error searching customer history for ID {customer_id}: {e}")
        if "search_customer_context" in str(e):
            logger.warning("search_customer_context RPC not available, using fallback search")
            return await _fallback_similarity_search(customer_id, query, similarity_threshold)
        _reset_supabase_client()
        raise RuntimeError(f"Vector search failed: {str(e)}")

async def _generate_embedding(text: str, dimensions: int = 1536) -> List[float]:
    """
    Generate an embedding vector using OpenAI's text-embedding-ada-002 model.
    
    Args:
        text (str): Input text to generate embedding for
        dimensions (int): Dimension of the embedding vector (default 1536 for OpenAI)
        
    Returns:
        List[float]: Embedding vector
    """
    import openai
    from tenacity import retry, stop_after_attempt, wait_exponential
    
    # Configure OpenAI client
    openai_api_key = os.environ.get("OPENAI_API_KEY")
    if not openai_api_key:
        logger.warning("OPENAI_API_KEY not found, falling back to dummy embeddings")
        return _generate_dummy_embedding(text, dimensions)
    
    # Define retry decorator for OpenAI API calls
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True
    )
    async def get_embedding():
        client = openai.AsyncOpenAI(api_key=openai_api_key)
        try:
            response = await client.embeddings.create(
                model="text-embedding-ada-002",
                input=text
            )
            return response.data[0].embedding
        except Exception as e:
            logger.error(f"OpenAI embedding generation failed: {e}")
            raise
    
    try:
        # Get embedding from OpenAI
        embedding = await get_embedding()
        return embedding
    except Exception as e:
        logger.warning(f"Failed to generate OpenAI embedding: {e}, falling back to dummy embedding")
        return _generate_dummy_embedding(text, dimensions)

def _generate_dummy_embedding(text: str, dimensions: int = 1536) -> List[float]:
    """Generate a deterministic dummy embedding for testing when OpenAI is unavailable.

    Uses a seeded RNG derived from the text hash so each distinct input produces
    a unique, uniformly-distributed vector rather than cycling 16 hash bytes.
    """
    seed = int(hashlib.md5(text.encode("utf-8")).hexdigest(), 16) % (2 ** 32)
    rng = random.Random(seed)
    return [round(rng.uniform(-1.0, 1.0), 6) for _ in range(dimensions)]

def _safe_ilike_pattern(raw: str) -> str:
    """Escape SQL wildcard characters so user input is treated as a literal string."""
    return "%" + raw.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _process_ticket_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Normalise raw support_ticket rows to the shared history record shape."""
    out = []
    for row in rows:
        row["source_type"] = "support_ticket"
        row["similarity"] = 0.5
        row["content"] = encode_apostrophes(
            row.get("content", "").encode("utf-8", errors="ignore").decode("utf-8")
        )
        out.append(row)
    return out


def _process_transcript_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Normalise raw meeting_transcript rows to the shared history record shape."""
    out = []
    for row in rows:
        row["source_type"] = "meeting_transcript"
        row["similarity"] = 0.5
        row["content"] = encode_apostrophes(
            row.pop("transcript_text", "").encode("utf-8", errors="ignore").decode("utf-8")
        )
        out.append(row)
    return out


async def _fallback_similarity_search(customer_id: str, query: str, similarity_threshold: float) -> List[Dict[str, Any]]:
    """Fallback text search when the pgvector RPC is unavailable.

    Uses escaped ilike patterns to avoid SQL wildcard injection.
    Falls back to fetching all recent records if no keyword match is found.
    """
    logger.warning("Using fallback similarity search (text-based, not vector-based)")

    try:
        supabase = await get_supabase()
        pattern = _safe_ilike_pattern(query)

        tickets_q, transcripts_q = await asyncio.gather(
            supabase.table("support_tickets")
                .select("id, customer_id, content, sentiment_score, created_at")
                .eq("customer_id", customer_id)
                .ilike("content", pattern)
                .limit(5)
                .execute(),
            supabase.table("meeting_transcripts")
                .select("id, customer_id, transcript_text, created_at")
                .eq("customer_id", customer_id)
                .ilike("transcript_text", pattern)
                .limit(5)
                .execute(),
        )

        results = (
            _process_ticket_rows(tickets_q.data or [])
            + _process_transcript_rows(transcripts_q.data or [])
        )

        # No keyword match — fall back to most recent records for this customer
        if not results:
            logger.info(f"No keyword match for '{query}', fetching recent history for {customer_id}")
            tickets_q, transcripts_q = await asyncio.gather(
                supabase.table("support_tickets")
                    .select("id, customer_id, content, sentiment_score, created_at")
                    .eq("customer_id", customer_id)
                    .limit(5)
                    .execute(),
                supabase.table("meeting_transcripts")
                    .select("id, customer_id, transcript_text, created_at")
                    .eq("customer_id", customer_id)
                    .limit(5)
                    .execute(),
            )
            results = (
                _process_ticket_rows(tickets_q.data or [])
                + _process_transcript_rows(transcripts_q.data or [])
            )

        # Fallback records carry similarity=0.5; only apply threshold filter when
        # a real similarity score is present (i.e. not the placeholder).
        filtered = [r for r in results if r.get("similarity", 0) >= min(similarity_threshold, 0.5)]

        if not filtered:
            logger.info(f"No documents found for customer {customer_id} after fallback search")
        return filtered

    except Exception as e:
        logger.error(f"Fallback search failed: {e}")
        raise RuntimeError(f"Fallback search failed: {str(e)}")

# Export tools for LangGraph integration
__all__ = ["get_customer_metrics", "search_customer_history"]

if __name__ == "__main__":
    # Simple test to verify tools are working
    async def test_tools():
        print("Testing tools module...")
        supabase = await get_supabase()
        print(f"Supabase client initialized: {supabase is not None}")
        
        # Test get_customer_metrics with a sample ID (if data exists)
        try:
            # Get first customer ID from database for testing
            sample_response = await supabase.table("customers").select("id", "name").limit(1).execute()
            if sample_response.data:
                sample_id = sample_response.data[0]["id"]
                sample_name = sample_response.data[0]["name"]
                
                print(f"\nTesting get_customer_metrics with ID: {sample_id}")
                metrics = await get_customer_metrics(sample_id)
                print(f"Customer name: {metrics.get('name', 'Unknown')}")
                
                print(f"\nTesting get_customer_metrics with Name: {sample_name}")
                metrics_by_name = await get_customer_metrics(sample_name)
                print(f"Customer ID from name lookup: {metrics_by_name.get('id', 'Unknown')}")
                
                print(f"\nTesting search_customer_history with ID: {sample_id}")
                history = await search_customer_history(sample_id, "test query")
                print(f"Found {len(history)} history items")
            else:
                print("\nNo customers found in database. Run seed_data.py first.")
        except Exception as e:
            print(f"\nTest failed: {e}")
        
        print("\nTools module ready for LangGraph integration.")

    import asyncio
    asyncio.run(test_tools())
