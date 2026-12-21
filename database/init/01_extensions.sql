-- =============================================================================
-- Synaptix — PostgreSQL initialisation (local development)
-- =============================================================================
-- Runs once, when the Postgres data volume is first created.
-- This file only enables required extensions. It deliberately creates NO
-- business tables: the relational schema belongs to Migration 001, which is a
-- later task (DOC-06 defines the schema; DOC-09 Phase 0 only establishes the
-- Alembic framework and its baseline).
-- =============================================================================

-- Dense vector storage and HNSW indexing (DR-04, DOC-06 §6).
CREATE EXTENSION IF NOT EXISTS vector;

-- Auxiliary extension used by pgvector for distance operator support.
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Deterministic UUID generation (gen_random_uuid is built into PostgreSQL 16,
-- so no extension is required; recorded here for reviewer clarity).
-- CREATE EXTENSION IF NOT EXISTS pgcrypto;
