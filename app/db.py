"""The two tables, stored in PostgreSQL with the pgvector extension."""

import psycopg

from app.settings import EMBED_SIZE

TABLES = f"""
CREATE EXTENSION IF NOT EXISTS vector SCHEMA public;

CREATE TABLE IF NOT EXISTS documents (
    id   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL UNIQUE,
    hash text NOT NULL  -- changes when the file or the settings change
);

CREATE TABLE IF NOT EXISTS passages (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    document_id bigint NOT NULL REFERENCES documents ON DELETE CASCADE,
    heading     text NOT NULL,
    url         text NOT NULL,
    text        text NOT NULL,
    embedding   vector({EMBED_SIZE}) NOT NULL,  -- for search by meaning
    words       tsvector GENERATED ALWAYS AS (  -- for search by keyword
        setweight(to_tsvector('english', heading), 'A') ||
        setweight(to_tsvector('english', text), 'B')
    ) STORED
);

CREATE INDEX IF NOT EXISTS passages_document ON passages (document_id);
CREATE INDEX IF NOT EXISTS passages_words ON passages USING gin (words);
"""
# There is no index on `embedding`: comparing a few thousand passages one by one
# takes milliseconds and never misses. Past about 100,000, look at HNSW.


def create_tables(conn: psycopg.Connection) -> None:
    conn.execute(TABLES)
