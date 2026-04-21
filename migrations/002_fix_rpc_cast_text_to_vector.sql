-- Alternative fix: Keep embedding as text but cast to vector in RPC functions.
-- This avoids altering column types and is backward compatible.

-- 1. Update match_support_tickets to cast text embedding to vector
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
    embedding text, -- keep as text for compatibility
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
        1 - (st.embedding::vector(1536) <=> query_embedding) as similarity
    FROM support_tickets st
    WHERE st.embedding IS NOT NULL
        AND 1 - (st.embedding::vector(1536) <=> query_embedding) > similarity_threshold
    ORDER BY st.embedding::vector(1536) <=> query_embedding
    LIMIT match_count;
END;
$$;

-- 2. Create a similar function for meeting_transcripts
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
    embedding text,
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
        1 - (mt.embedding::vector(1536) <=> query_embedding) as similarity
    FROM meeting_transcripts mt
    WHERE mt.embedding IS NOT NULL
        AND 1 - (mt.embedding::vector(1536) <=> query_embedding) > similarity_threshold
    ORDER BY mt.embedding::vector(1536) <=> query_embedding
    LIMIT match_count;
END;
$$;

-- 3. Combined search function (optional)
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
    embedding text,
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
        1 - (st.embedding::vector(1536) <=> query_embedding) as similarity
    FROM support_tickets st
    WHERE st.embedding IS NOT NULL
        AND 1 - (st.embedding::vector(1536) <=> query_embedding) > similarity_threshold)
    UNION ALL
    (SELECT
        mt.id,
        mt.customer_id,
        mt.transcript_text as content,
        'meeting_transcript' as source_type,
        mt.embedding,
        mt.created_at,
        1 - (mt.embedding::vector(1536) <=> query_embedding) as similarity
    FROM meeting_transcripts mt
    WHERE mt.embedding IS NOT NULL
        AND 1 - (mt.embedding::vector(1536) <=> query_embedding) > similarity_threshold)
    ORDER BY similarity DESC
    LIMIT match_count;
END;
$$;

-- Note: The embedding column remains as text, but the RPC functions cast to vector for similarity calculations.
-- This ensures the search works while maintaining compatibility with existing insertions.