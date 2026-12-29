-- ==============================================================================
-- Vidya Phase 06: Multi-Chat, Auth & Supabase Postgres Relational Schema
-- ==============================================================================
-- Run in Supabase SQL Editor to provision multi-tenant tables, JSONB columns,
-- unique constraints, and cascade deletes.

CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS vector;

-- 1. Users (Custom Argon2id + HttpOnly JWT Auth & Guest/Demo Role)
CREATE TABLE IF NOT EXISTS users (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email text UNIQUE NOT NULL,
    password_hash text NOT NULL,
    role text NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'guest')),
    created_at timestamptz NOT NULL DEFAULT now()
);

-- 2. Chats (Per-user conversation threads)
CREATE TABLE IF NOT EXISTS chats (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

-- 3. Documents (Private Supabase Storage metadata + SHA-256 deduplication)
CREATE TABLE IF NOT EXISTS documents (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    file_name text NOT NULL,
    file_hash text NOT NULL,
    storage_path text NOT NULL,
    size_bytes bigint NOT NULL,
    page_count integer NOT NULL DEFAULT 0,
    chunk_count integer NOT NULL DEFAULT 0,
    embedding_model text NOT NULL,
    is_demo_seed boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (user_id, file_hash)
);

-- 4. Chat Documents (Many-to-many join between chats and documents)
CREATE TABLE IF NOT EXISTS chat_documents (
    chat_id uuid NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
    document_id uuid NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    attached_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (chat_id, document_id)
);

-- 5. Messages (Chat turns with structured citations and graph payloads)
CREATE TABLE IF NOT EXISTS messages (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    chat_id uuid NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
    role text NOT NULL CHECK (role IN ('user', 'assistant')),
    content text NOT NULL,
    citations_json jsonb NOT NULL DEFAULT '[]'::jsonb,
    graph_payload jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now()
);

-- Performance Indexes
CREATE INDEX IF NOT EXISTS idx_chats_user_updated
    ON chats (user_id, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_documents_user
    ON documents (user_id);

CREATE INDEX IF NOT EXISTS idx_messages_chat_created
    ON messages (chat_id, created_at ASC);

-- 6. Document Chunks (Supabase pgvector 3072-dim halfvec HNSW + Multi-Tenant Scoping)
CREATE TABLE IF NOT EXISTS document_chunks (
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    document_id uuid NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    chunk_index integer NOT NULL,
    content text NOT NULL,
    metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
    embedding halfvec(3072) NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_document_chunks_user_doc
    ON document_chunks (user_id, document_id, chunk_index);

CREATE INDEX IF NOT EXISTS idx_document_chunks_embedding_hnsw
    ON document_chunks USING hnsw (embedding halfvec_cosine_ops);

CREATE OR REPLACE FUNCTION match_document_chunks(
    query_embedding text,
    filter_user_id uuid,
    filter_document_ids uuid[],
    match_count integer DEFAULT 10
)
RETURNS TABLE (
    id uuid,
    document_id uuid,
    chunk_index integer,
    content text,
    metadata jsonb,
    similarity double precision
)
LANGUAGE sql
STABLE
AS $$
    SELECT
        dc.id,
        dc.document_id,
        dc.chunk_index,
        dc.content,
        dc.metadata,
        (1.0 - (dc.embedding <=> query_embedding::halfvec(3072)))::double precision AS similarity
    FROM document_chunks dc
    WHERE dc.user_id = filter_user_id
      AND dc.document_id = ANY(filter_document_ids)
    ORDER BY dc.embedding <=> query_embedding::halfvec(3072) ASC
    LIMIT GREATEST(match_count, 1);
$$;

-- Row Level Security (Lock down anon/public access; backend uses service_role key)
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE chats ENABLE ROW LEVEL SECURITY;
ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE chat_documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE document_chunks ENABLE ROW LEVEL SECURITY;

-- Grant full privileges to backend service_role (keeps anon/authenticated locked down via RLS)
GRANT USAGE ON SCHEMA public TO service_role;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO service_role;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO service_role;
GRANT EXECUTE ON FUNCTION match_document_chunks(text, uuid, uuid[], integer) TO service_role;
