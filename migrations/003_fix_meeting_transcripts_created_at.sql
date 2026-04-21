-- Migration to fix missing created_at column in meeting_transcripts table
-- This fixes the error: "column mt.created_at does not exist"

-- Add created_at column to meeting_transcripts if it doesn't exist
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 
        FROM information_schema.columns 
        WHERE table_name = 'meeting_transcripts' 
        AND column_name = 'created_at'
    ) THEN
        ALTER TABLE meeting_transcripts 
        ADD COLUMN created_at timestamptz DEFAULT now();
        
        RAISE NOTICE 'Added created_at column to meeting_transcripts table';
        
        -- Update existing records to have a created_at timestamp
        UPDATE meeting_transcripts 
        SET created_at = now() 
        WHERE created_at IS NULL;
    ELSE
        RAISE NOTICE 'created_at column already exists in meeting_transcripts';
    END IF;
END $$;

-- Update the search_customer_context function to ensure it works with the new column
-- First check which version of the function exists and update accordingly

DO $$
BEGIN
    -- Check if search_customer_context exists and has vector(1536) parameter
    IF EXISTS (
        SELECT 1 
        FROM information_schema.routines 
        WHERE routine_name = 'search_customer_context' 
        AND specific_schema = 'public'
    ) THEN
        -- Drop and recreate with proper column references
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
        
        RAISE NOTICE 'Updated search_customer_context function';
    END IF;
END $$;

-- Also update the text version if it exists
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 
        FROM information_schema.routines 
        WHERE routine_name = 'search_customer_context_text' 
        AND specific_schema = 'public'
    ) THEN
        DROP FUNCTION IF EXISTS search_customer_context_text;
        
        CREATE OR REPLACE FUNCTION search_customer_context_text(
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
        
        RAISE NOTICE 'Updated search_customer_context_text function';
    END IF;
END $$;

COMMENT ON FUNCTION search_customer_context IS 'Combined search across support tickets and meeting transcripts - fixed created_at column issue';