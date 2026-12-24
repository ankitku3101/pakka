-- Knowledge index for hybrid search (PLAN 2.1): policy pages, FAQ, product descriptions.
-- `make index` rebuilds every row; nothing else writes here.

CREATE TABLE kb_chunks (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source text NOT NULL,  -- named in answers: "returns.md", "product: <title>"
    title text NOT NULL,
    content text NOT NULL,
    tsv tsvector GENERATED ALWAYS AS (to_tsvector('english', title || ' ' || content)) STORED,
    embedding vector(768) NOT NULL  -- gemini-embedding-001 at output_dimensionality 768
);
CREATE INDEX ON kb_chunks USING gin (tsv);
CREATE INDEX ON kb_chunks USING hnsw (embedding vector_cosine_ops);
