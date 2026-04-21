-- Migration to fix embedding column type from text to vector(1536)
-- This ensures vector similarity search works correctly.

-- Enable pgvector extension if not already enabled
CREATE EXTENSION IF NOT EXISTS vector;

-- 1. Convert support_tickets.embedding from text to vector(1536)
-- The column currently stores JSON array as text, e.g., '[0.1, -0.2, ...]'
-- We need to parse the JSON, convert to float array, then cast to vector.
-- Using a USING clause with custom conversion.
ALTER TABLE support_tickets 
ALTER COLUMN embedding TYPE vector(1536) 
USING (
    CASE 
        WHEN embedding IS NULL THEN NULL
        ELSE (SELECT array_agg(val::float) FROM jsonb_array_elements_text(embedding::jsonb) val)::vector(1536)
    END
);

-- 2. Convert meeting_transcripts.embedding similarly
ALTER TABLE meeting_transcripts 
ALTER COLUMN embedding TYPE vector(1536) 
USING (
    CASE 
        WHEN embedding IS NULL THEN NULL
        ELSE (SELECT array_agg(val::float) FROM jsonb_array_elements_text(embedding::jsonb) val)::vector(1536)
    END
);

-- 3. Ensure the RPC function match_support_tickets uses the vector column correctly.
-- Drop existing function and recreate with proper signature.
DROP FUNCTION IF EXISTS match_support_tickets;
CREATE OR REPLACE FUNCTION match_support_tickets(
    query_embedding vector(1536),
    similarity_threshold float,
    match_count int
)
RETURNS TABLE (
    id uuid,
    customer_id uuid,
    content text,
    sentiment_score integer,
    embedding vector(1536),
    created_at timestamptz,
    similarity float
)
LANGUAGE plpgsql
AS $$
BEGIN
    RETURN QUERY
    SELECT
        st.id,
        st.customer_id,
        st.content,
        st.sentiment_score,
        st.embedding,
        st.created_at,
        1 - (st.embedding <=> query_embedding) as similarity
    FROM support_tickets st
    WHERE st.embedding IS NOT NULL
        AND 1 - (st.embedding <=> query_embedding) > similarity_threshold
    ORDER BY st.embedding <=> query_embedding
    LIMIT match_count;
END;
$$;

-- 4. Create a similar RPC function for meeting_transcripts if needed.
DROP FUNCTION IF EXISTS match_meeting_transcripts;
CREATE OR REPLACE FUNCTION match_meeting_transcripts(
    query_embedding vector(1536),
    similarity_threshold float,
    match_count int
)
RETURNS TABLE (
    id uuid,
    customer_id uuid,
    transcript_text text,
    embedding vector(1536),
    created_at timestamptz,
    similarity float
)
LANGUAGE plpgsql
AS $$
BEGIN
    RETURN QUERY
    SELECT
        mt.id,
        mt.customer_id,
        mt.transcript_text,
        mt.embedding,
        mt.created_at,
        1 - (mt.embedding <=> query_embedding) as similarity
    FROM meeting_transcripts mt
    WHERE mt.embedding IS NOT NULL
        AND 1 - (mt.embedding <=> query_embedding) > similarity_threshold
    ORDER BY mt.embedding <=> query_embedding
    LIMIT match_count;
END;
$$;

-- 5. Create a combined search function that searches both tables (optional)
DROP FUNCTION IF EXISTS search_customer_context;
CREATE OR REPLACE FUNCTION search_customer_context(
    query_embedding vector(1536),
    similarity_threshold float,
    match_count int
)
RETURNS TABLE (
    id uuid,
    customer_id uuid,
    content text,
    source_type text,
    embedding vector(1536),
    created_at timestamptz,
    similarity float
)
LANGUAGE plpgsql
AS $$
BEGIN
    RETURN QUERY
    (SELECT
        st.id,
        st.customer_id,
        st.content,
        'support_ticket' as source_type,
        st.embedding,
        st.created_at,
        1 - (st.embedding <=> query_embedding) as similarity
    FROM support_tickets st
    WHERE st.embedding IS NOT NULL
        AND 1 - (st.embedding <=> query_embedding) > similarity_threshold)
    UNION ALL
    (SELECT
        mt.id,
        mt.customer_id,
        mt.transcript_text as content,
        'meeting_transcript' as source_type,
        mt.embedding,
        mt.created_at,
        1 - (mt.embedding <=> query_embedding) as similarity
    FROM meeting_transcripts mt
    WHERE mt.embedding IS NOT NULL
        AND 1 - (mt.embedding <=> query_embedding) > similarity_threshold)
    ORDER BY similarity DESC
    LIMIT match_count;
END;
$$;

-- 6. Update the search_customer_history tool to use the new combined function
-- (This is a note for developers, not a SQL command.)

COMMENT ON FUNCTION match_support_tickets IS 'Vector similarity search over support tickets. Returns tickets with similarity score.';
COMMENT ON FUNCTION match_meeting_transcripts IS 'Vector similarity search over meeting transcripts.';
COMMENT ON FUNCTION search_customer_context IS 'Combined search across support tickets and meeting transcripts.';