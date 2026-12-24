"""
Unit tests for the model providers and limit handling — all network calls are
faked, so no key or quota is used.
Run: cd backend && .venv/bin/python -m pytest tests/test_providers.py -v
"""
import sys
from datetime import datetime, timezone
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from openai import InternalServerError, RateLimitError

sys.path.insert(0, ".")

from src.api.dependencies import get_qdrant
from src.api.routes import query as query_route
from src.errors import ProviderRateLimitError
from src.generation import generator
from src.ingestion import embedder, pipeline
from src.storage.article_store import insert_article
from tests.conftest import make_article

CHUNK = {
    "text": "Chip supply is tight.",
    "title": "Chip News",
    "source": "TestFeed",
    "url": "https://example.com/chips",
    "published_at": 1719446400,
}


# ── embedder ──────────────────────────────────────────────────────────────────

def _fake_embedding_api(monkeypatch, status=200, vector_size=embedder.DIMENSIONS):
    """Replace httpx.post; returns the list of calls made."""
    calls = []

    def fake_post(url, json, headers, timeout):
        calls.append({"url": url, "json": json, "headers": headers})
        payload = {"embeddings": [{"values": [0.1] * vector_size} for _ in json["requests"]]}
        return httpx.Response(status, json=payload, request=httpx.Request("POST", url))

    monkeypatch.setattr(embedder.httpx, "post", fake_post)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    return calls


class TestEmbedder:

    def test_question_request_shape(self, monkeypatch):
        calls = _fake_embedding_api(monkeypatch)

        vector = embedder.embed_text("chip shortage?")

        assert len(vector) == embedder.DIMENSIONS
        assert calls[0]["url"].endswith("gemini-embedding-2:batchEmbedContents")
        assert "test-key" not in calls[0]["url"]
        assert calls[0]["headers"]["x-goog-api-key"] == "test-key"
        request = calls[0]["json"]["requests"][0]
        assert request["model"] == "models/gemini-embedding-2"
        assert request["outputDimensionality"] == embedder.DIMENSIONS
        assert request["content"]["parts"][0]["text"] == "task: search result | query: chip shortage?"

    def test_chunks_use_document_prefix_with_title(self, monkeypatch):
        calls = _fake_embedding_api(monkeypatch)

        embedder.embed_chunks([dict(CHUNK)])

        text = calls[0]["json"]["requests"][0]["content"]["parts"][0]["text"]
        assert text == "title: Chip News | text: Chip supply is tight."

    def test_chunks_are_split_into_batches_one_vector_each(self, monkeypatch):
        calls = _fake_embedding_api(monkeypatch)
        chunks = [dict(CHUNK) for _ in range(embedder.BATCH_SIZE + 1)]

        embedded = embedder.embed_chunks(chunks)

        assert [len(c["json"]["requests"]) for c in calls] == [embedder.BATCH_SIZE, 1]
        assert all("embedding" in c for c in embedded)

    def test_429_raises_limit_error_without_retry(self, monkeypatch):
        calls = _fake_embedding_api(monkeypatch, status=429)

        with pytest.raises(ProviderRateLimitError):
            embedder.embed_text("q")
        assert len(calls) == 1

    def test_wrong_vector_size_is_rejected(self, monkeypatch):
        _fake_embedding_api(monkeypatch, vector_size=3072)

        with pytest.raises(RuntimeError, match="dimensional"):
            embedder.embed_text("q")

    def test_missing_key_is_reported(self, monkeypatch):
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)

        with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
            embedder.embed_text("q")


# ── generator ─────────────────────────────────────────────────────────────────

def _limit_error() -> RateLimitError:
    response = httpx.Response(429, request=httpx.Request("POST", generator.BASE_URL))
    return RateLimitError("limit", response=response, body=None)


def _completion(text: str):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=text), finish_reason="stop")],
        usage=SimpleNamespace(total_tokens=2, prompt_tokens=1, completion_tokens=1),
    )


def _fake_chat_api(monkeypatch, limited_models):
    """Fake client that refuses `limited_models`; returns the list of calls made."""
    calls = []

    def create(**kwargs):
        calls.append(kwargs)
        if kwargs["model"] in limited_models:
            raise _limit_error()
        return _completion(f"answer from {kwargs['model']}")

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    monkeypatch.setattr(generator, "_get_client", lambda: client)
    return calls


class TestGeneratorFallback:

    def test_primary_model_answers_when_it_has_quota(self, monkeypatch):
        calls = _fake_chat_api(monkeypatch, limited_models=set())

        _, answer = generator.generate_answer("q", [CHUNK])

        assert answer == f"answer from {generator.MODEL}"
        assert len(calls) == 1
        assert calls[0]["extra_body"] == {"reasoning_effort": "low"}

    def test_falls_back_when_primary_is_limited(self, monkeypatch):
        calls = _fake_chat_api(monkeypatch, limited_models={generator.MODEL})

        _, answer = generator.generate_answer("q", [CHUNK])

        assert answer == f"answer from {generator.FALLBACK_MODEL}"
        assert [c["model"] for c in calls] == [generator.MODEL, generator.FALLBACK_MODEL]

    def test_falls_back_when_primary_is_down(self, monkeypatch):
        request = httpx.Request("POST", generator.BASE_URL)
        overloaded = InternalServerError(
            "overloaded", response=httpx.Response(503, request=request), body=None
        )

        def fake_call(client, model, system_prompt, user_prompt):
            if model == generator.MODEL:
                raise overloaded
            return _completion("backup answer")

        monkeypatch.setattr(generator, "_get_client", lambda: None)
        monkeypatch.setattr(generator, "_call_chat_completion", fake_call)

        assert generator.generate_answer("q", [CHUNK]) == (generator.FALLBACK_MODEL, "backup answer")

    def test_raises_limit_error_when_both_are_limited(self, monkeypatch):
        _fake_chat_api(monkeypatch, limited_models={generator.MODEL, generator.FALLBACK_MODEL})

        with pytest.raises(ProviderRateLimitError):
            generator.generate_answer("q", [CHUNK])

    def test_never_falls_back_to_the_openai_key(self, monkeypatch):
        monkeypatch.setattr(generator, "_client", None)
        monkeypatch.setenv("OPENAI_API_KEY", "other-providers-key")
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)

        with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
            generator._get_client()


# ── API and pipeline reaction to limits ───────────────────────────────────────

def _raise_limit(*args, **kwargs):
    raise ProviderRateLimitError("limit")


class TestLimitHandling:

    def test_query_returns_429_with_message(self, monkeypatch):
        monkeypatch.setattr(query_route, "answer_question", _raise_limit)
        app = FastAPI()
        app.include_router(query_route.router)
        app.dependency_overrides[get_qdrant] = lambda: None

        response = TestClient(app).post("/query", json={"question": "news?"})

        assert response.status_code == 429
        assert response.json()["detail"] == query_route.LIMIT_MESSAGE

    def test_pipeline_stops_at_first_limit_error(self, monkeypatch, in_memory_db):
        now = datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        for n in range(3):
            insert_article(in_memory_db, make_article(url=f"https://example.com/{n}", published_at=now))
        attempts = []

        def refuse(chunks):
            attempts.append(chunks)
            _raise_limit()

        monkeypatch.setattr(pipeline, "get_connection", lambda: in_memory_db)
        monkeypatch.setattr(pipeline, "get_client", lambda: None)
        monkeypatch.setattr(pipeline, "ensure_collection", lambda client: None)
        monkeypatch.setattr(pipeline, "embed_chunks", refuse)

        pipeline.run()

        assert len(attempts) == 1
        pending = in_memory_db.execute("SELECT count(*) FROM articles WHERE is_embedded = 0")
        assert pending.fetchone()[0] == 3
