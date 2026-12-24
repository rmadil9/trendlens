# TrendLens Test Suite

This suite is divided into fast, deterministic **Unit Tests** (no network/external database) and **Integration Tests** (requires a running Qdrant instance and Gemini API key).

## Running Tests

Install once: `pip install -r requirements-dev.txt`

- **Unit tests only (CI default):** `pytest -m "not integration"`
- **Integration tests only:** `pytest -m "integration"`
- **All tests:** `pytest`

## Unit Tests

- `test_article_store.py`: Tests SQLite schema, duplication checks, and embedding queues using an in-memory database.
- `test_claude_answers.py`: Tests Claude's search loop, citation numbers, the daily budget, the article check and the switch to Gemini, with the APIs faked.
- `test_cleaner.py`: Verifies HTML tag stripping and short-article rejection logic.
- `test_eval_checks.py`: Tests the eval checks that need no AI: refusals, citations, expected facts and planted text.
- `test_fetcher.py`: Tests RSS date parsing and entry extraction with mocked HTTP calls.
- `test_ingestion_storage.py`: Tests chunker boundaries, dense embedder payload construction, and Qdrant operations.
- `test_mcp_server.py`: Calls the MCP tools through an in-memory client, with search and Qdrant faked.
- `test_providers.py`: Tests Gemini embeddings and answers, the fallback model and quota limits, with the network faked.
- `test_retrieval_components.py`: Tests BM25 sparse logic, vector point construction, and CrossEncoder reranker sorting.
- `test_retriever.py`: Tests the string-to-timestamp time boundary logic (e.g., converting "today" into an epoch).
- `test_seed_feeds.py`: Tests that feeds take turns under the per-run article cap.
- `test_sources.py`: Validates the URL-based source deduplication engine.

## Integration Tests (`@pytest.mark.integration`)

- `test_retriever.py`: End-to-end semantic pipeline test validating Dense + Sparse + RRF fusion + CrossEncoder Reranking using live Qdrant and Gemini.

## Remaining Test Gaps (Suggested Next Steps)

- **API Endpoint Tests:** `/health` has no test, and `/query` is tested only for the 429 answer.
- **Full Pipeline E2E:** A complete integration test pushing an actual RSS XML down the entire ingestion pipeline to final Qdrant storage.
