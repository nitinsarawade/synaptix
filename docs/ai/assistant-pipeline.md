# Synaptix AI Assistant & RAG Pipeline

## 1. Retrieval & Generation Flow

1. **Scope Filtering**: `retriever.py` enforces `workspace_id`, excludes soft-deleted documents (`deleted_at IS NULL`), and filters to selected `document_ids` when specified.
2. **Reranking (`reranker.py`)**:
   - Sends retrieved candidate chunks only (never full documents) to Cohere `rerank-v5.0-fast` (`timeout=800 ms`, `cutoff=0.35`, OD-06).
   - On timeout or missing `COHERE_API_KEY`, falls back cleanly to dense cosine cutoff (`0.55`) when OpenAI embeddings are configured, or `local_hybrid_fallback` (`lexical_score >= 0.14`, `combined_local >= 0.14`) in offline local environments.
3. **Prompt Injection Isolation (`generator.py`)**: All retrieved chunks are wrapped in `<untrusted_document_context>` tags with explicit system instructions to treat document contents strictly as untrusted data.
4. **LLM Routing & Honest Fallback (`OD-05`)**:
   - Live mode calls LiteLLM (`gemini/gemini-3.8-flash` primary, `openai/gpt-5.4-mini` fallback) with recent conversation history for follow-ups.
   - General knowledge / greeting prompts invoke `generate_general_or_live_answer` and clearly label general knowledge outside workspace files.
   - When live keys are unconfigured or fail, Synaptix deterministically selects matching sentences (`_extractive_grounded_answer` preserving wrapped paragraphs and inline numbered section headings), sets `live_llm_used=False`, and labels responses honestly as `"Passage Extraction (Local Fallback)"`.
5. **Streaming & Controls**: `POST /api/v1/workspaces/{wsId}/conversations/{convId}/messages/stream` emits SSE `event: delta` and `event: complete` frames; frontend supports `Stop` (`AbortController`), `Retry`, conversation rename (`PATCH`), delete (`DELETE`), and citation `?page=N` deep links.

## 2. Repeatable Evaluation

Run `backend/.venv/Scripts/python.exe tests/eval/run_rag_eval.py` to test 8 core categories (`objective`, `methodology`, `findings`, `limitations`, `comparison`, `followup`, `insufficient`, `general`) end-to-end.
