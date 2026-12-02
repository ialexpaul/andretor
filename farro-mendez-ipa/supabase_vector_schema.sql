-- ============================================================
-- FARRO MENDEZ CORPORATION S.A.C. — IPA Platform
-- Extensión pgvector: Base de Datos Vectorial en Supabase
-- Ejecutar en: Supabase Dashboard > SQL Editor > New Query
-- ============================================================

-- 1. Habilitar la extensión pgvector (soportada nativamente por Supabase)
CREATE EXTENSION IF NOT EXISTS vector;

-- 2. Tabla de embeddings del catálogo de productos
--    Usada por SupabaseVectorStore de LangChain para RAG semántico
CREATE TABLE IF NOT EXISTS inventario_embeddings (
    id          BIGSERIAL   PRIMARY KEY,
    content     TEXT        NOT NULL,       -- Texto descriptivo del producto (para RAG)
    metadata    JSONB       DEFAULT '{}',   -- Metadatos: codigo, nombre, precio, stock
    embedding   VECTOR(3072)                -- Dimensión del modelo gemini-embedding-001
);

-- 3. Índice de similitud coseno (IVFFlat — eficiente para catálogos pequeños)
CREATE INDEX IF NOT EXISTS idx_inventario_embeddings_ivfflat
ON inventario_embeddings
USING ivfflat (embedding vector_cosine_ops)
WITH (lists = 10);

-- 4. Función de búsqueda semántica (REQUERIDA por LangChain SupabaseVectorStore)
--    Permite consultas del tipo: "buscar productos similares a este texto"
CREATE OR REPLACE FUNCTION match_productos(
    query_embedding VECTOR(3072),
    match_count     INT     DEFAULT 5,
    filter          JSONB   DEFAULT '{}'::JSONB
)
RETURNS TABLE (
    id          BIGINT,
    content     TEXT,
    metadata    JSONB,
    similarity  FLOAT
)
LANGUAGE plpgsql
AS $$
BEGIN
    RETURN QUERY
    SELECT
        ie.id,
        ie.content,
        ie.metadata,
        1 - (ie.embedding <=> query_embedding) AS similarity
    FROM inventario_embeddings ie
    WHERE ie.metadata @> filter
    ORDER BY ie.embedding <=> query_embedding
    LIMIT match_count;
END;
$$;

