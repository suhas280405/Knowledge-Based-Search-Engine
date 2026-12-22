-- Dedicated application schema. No existing project tables are modified.
CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA extensions;
CREATE SCHEMA IF NOT EXISTS knowledge_demo;
REVOKE ALL ON SCHEMA knowledge_demo FROM PUBLIC, anon, authenticated;

CREATE TABLE IF NOT EXISTS knowledge_demo.sessions (
    digest text PRIMARY KEY, owner text NOT NULL, expires double precision NOT NULL
);
CREATE TABLE IF NOT EXISTS knowledge_demo.workspaces (
    owner text PRIMARY KEY, expires double precision NOT NULL
);
CREATE TABLE IF NOT EXISTS knowledge_demo.demo_usage (
    day text NOT NULL, bucket text NOT NULL, used integer NOT NULL,
    PRIMARY KEY(day, bucket)
);
CREATE TABLE IF NOT EXISTS knowledge_demo.documents (
    namespace text NOT NULL, document_id text NOT NULL, owner_id text NOT NULL,
    payload jsonb NOT NULL, PRIMARY KEY(namespace, document_id)
);
CREATE TABLE IF NOT EXISTS knowledge_demo.attempts (
    namespace text NOT NULL, document_id text NOT NULL, payload jsonb NOT NULL,
    PRIMARY KEY(namespace, document_id)
);
CREATE TABLE IF NOT EXISTS knowledge_demo.chunks (
    namespace text NOT NULL, id text NOT NULL, content text NOT NULL,
    metadata jsonb NOT NULL, embedding extensions.vector(384) NOT NULL,
    PRIMARY KEY(namespace, id)
);
CREATE INDEX IF NOT EXISTS chunks_namespace_idx ON knowledge_demo.chunks(namespace);
REVOKE ALL ON ALL TABLES IN SCHEMA knowledge_demo FROM PUBLIC, anon, authenticated;
ALTER TABLE knowledge_demo.sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE knowledge_demo.workspaces ENABLE ROW LEVEL SECURITY;
ALTER TABLE knowledge_demo.demo_usage ENABLE ROW LEVEL SECURITY;
ALTER TABLE knowledge_demo.documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE knowledge_demo.attempts ENABLE ROW LEVEL SECURITY;
ALTER TABLE knowledge_demo.chunks ENABLE ROW LEVEL SECURITY;
