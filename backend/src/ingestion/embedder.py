import logging
import os

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception

from src.errors import ProviderRateLimitError

logger = logging.getLogger(__name__)

# Changing MODEL or DIMENSIONS changes the vector space: vectors from the old
# and new setup cannot be compared, so it also needs a new Qdrant collection
# (see vector_store.COLLECTION) and a re-embed. That is why neither is an env var.
MODEL = "gemini-embedding-2"
DIMENSIONS = 768         # requested from the API — Qdrant collection must match
BATCH_SIZE = 20          # ~12k tokens per request at our chunk size

# Gemini's native batch method, not its OpenAI-compatible endpoint: for this
# model a plain list of inputs yields ONE combined vector, while
# batchEmbedContents returns one vector per request in the list.
_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:batchEmbedContents"
_TIMEOUT_SECONDS = 60


def embed_text(text: str) -> list[float]:
    """Embed a user question — the public entry point for callers outside
    ingestion/ that need one-off embeddings."""
    return _embed_texts([_as_query(text)])[0]


def embed_chunks(chunks: list[dict]) -> list[dict]:
    """
    Add an 'embedding' key (list[float], len=DIMENSIONS) to each chunk dict.
    Sends texts in batches to stay within API limits.
    Returns the same chunks with embeddings attached.
    """
    texts = [_as_document(c["title"], c["text"]) for c in chunks]
    vectors = _embed_texts(texts)

    for chunk, vector in zip(chunks, vectors):
        chunk["embedding"] = vector

    return chunks


# gemini-embedding-2 has no task_type field: the model is told whether a text is
# a question or a document through these prefixes. Both sides must keep using
# them, or retrieval quality drops without any error.
def _as_query(question: str) -> str:
    return f"task: search result | query: {question}"


def _as_document(title: str, text: str) -> str:
    return f"title: {title or 'none'} | text: {text}"


def _embed_texts(texts: list[str]) -> list[list[float]]:
    """Call the API in batches, return flat list of vectors in the same order."""
    all_vectors = []

    for i in range(0, len(texts), BATCH_SIZE):
        batch = texts[i : i + BATCH_SIZE]
        vectors = _call_batch_embed(batch)

        # A wrong count or size would otherwise surface later, as vectors
        # attached to the wrong chunks or a confusing Qdrant error.
        if len(vectors) != len(batch):
            raise RuntimeError(f"Expected {len(batch)} embeddings, got {len(vectors)}")
        if any(len(v) != DIMENSIONS for v in vectors):
            raise RuntimeError(f"Expected {DIMENSIONS}-dimensional embeddings")

        all_vectors.extend(vectors)
        logger.debug("Embedded batch %d-%d", i, i + len(batch))

    return all_vectors


def _is_transient(error: BaseException) -> bool:
    # Network trouble and 5xx may succeed on retry. A 429 or other 4xx won't
    # within a few seconds.
    if isinstance(error, httpx.TransportError):
        return True
    return isinstance(error, httpx.HTTPStatusError) and error.response.status_code >= 500


@retry(
    retry=retry_if_exception(_is_transient),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    reraise=True,
)
def _call_batch_embed(texts: list[str]) -> list[list[float]]:
    api_key = os.getenv("GEMINI_API_KEY")  # read at call time, so imports work without a key
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set")

    body = {
        "requests": [
            {
                "model": f"models/{MODEL}",
                "content": {"parts": [{"text": text}]},
                "outputDimensionality": DIMENSIONS,
            }
            for text in texts
        ]
    }
    # Key in a header, never in the URL — URLs end up in logs and error messages.
    response = httpx.post(
        _URL, json=body, headers={"x-goog-api-key": api_key}, timeout=_TIMEOUT_SECONDS
    )

    if response.status_code == 429:
        # The body names which quota ran out (per minute or per day).
        logger.warning("Embedding 429: %s", response.text[:1500])
        raise ProviderRateLimitError(f"Embedding limit reached for {MODEL}")
    if response.is_error:
        logger.error("Embedding request failed (%d): %s", response.status_code, response.text[:500])
    response.raise_for_status()

    return [item["values"] for item in response.json()["embeddings"]]
