-- 004_add_customer_id_filter_to_rpc.sql
-- Adds optional customer_id filtering to vector search RPCs to prevent "crowding out".

-- 1. Update match_support_tickets
DROP FUNCTION IF EXISTS match_support_tickets;
CREATE OR REPLACE FUNCTION match_support_tickets(
    query_embedding vector(1536),
    similarity_threshold float,
    match_count int,
    p_customer_id uuid DEFAULT NULL
)
RETURNS TABLE (
    id uuid,
    customer_id uuid,
    content text,
    sentiment_score integer,
    embedding text,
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
        AND (p_customer_id IS NULL OR st.customer_id = p_customer_id)
        AND 1 - (st.embedding::vector(1536) <=> query_embedding) > similarity_threshold
    ORDER BY st.embedding::vector(1536) <=> query_embedding
    LIMIT match_count;
END;
$$;

-- 2. Update match_meeting_transcripts
DROP FUNCTION IF EXISTS match_meeting_transcripts;
CREATE OR REPLACE FUNCTION match_meeting_transcripts(
    query_embedding vector(1536),
    similarity_threshold float,
    match_count int,
    p_customer_id uuid DEFAULT NULL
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
        AND (p_customer_id IS NULL OR mt.customer_id = p_customer_id)
        AND 1 - (mt.embedding::vector(1536) <=> query_embedding) > similarity_threshold
    ORDER BY mt.embedding::vector(1536) <=> query_embedding
    LIMIT match_count;
END;
$$;

-- 3. Update search_customer_context
DROP FUNCTION IF EXISTS search_customer_context;
CREATE OR REPLACE FUNCTION search_customer_context(
    query_embedding vector(1536),
    similarity_threshold float,
    match_count int,
    p_customer_id uuid DEFAULT NULL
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
        AND (p_customer_id IS NULL OR st.customer_id = p_customer_id)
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
        AND (p_customer_id IS NULL OR mt.customer_id = p_customer_id)
        AND 1 - (mt.embedding::vector(1536) <=> query_embedding) > similarity_threshold)
    ORDER BY similarity DESC
    LIMIT match_count;
END;
$$;
