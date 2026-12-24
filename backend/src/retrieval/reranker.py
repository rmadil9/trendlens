import logging
import os
from collections import Counter

from sentence_transformers import CrossEncoder

logger = logging.getLogger(__name__)

RERANK_MODEL = os.getenv("RERANK_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2")

# How many tokens (words or word pieces) of each question + chunk pair the model
# reads; the rest is ignored for scoring only. Re-ranking is the slowest step of a
# question on a CPU server: 256 instead of the model's 512 roughly halves it.
MAX_TOKENS = int(os.getenv("RERANK_MAX_TOKENS", "256"))

# A long article is split into many chunks that all score alike. Without a limit
# one article can fill every slot, and the answer rests on a single source.
MAX_CHUNKS_PER_ARTICLE = int(os.getenv("MAX_CHUNKS_PER_ARTICLE", "2"))

_model: CrossEncoder | None = None


def _get_model() -> CrossEncoder:
    # Lazy init — same reasoning as embedder._get_client(): avoids loading
    # the model at import time, which breaks tests that don't need it.
    global _model
    if _model is None:
        _model = CrossEncoder(RERANK_MODEL, max_length=MAX_TOKENS)
    return _model


def rerank(question: str, chunks: list[dict], top_k: int) -> list[dict]:
    """
    Score each (question, chunk text) pair jointly with a cross-encoder —
    more accurate than the fused RRF ordering, which only ranks by position
    in two independent single-vector searches. Returns up to top_k chunks, at
    most MAX_CHUNKS_PER_ARTICLE from any one article, each carrying an added
    'rerank_score' field alongside the existing fusion 'score'.

    Precision pass only — cannot recover chunks that weren't in the fused
    candidate list to begin with.
    """
    if not chunks:
        return chunks

    model = _get_model()
    pairs = [(question, chunk["text"]) for chunk in chunks]
    scores = model.predict(pairs)

    for chunk, score in zip(chunks, scores):
        chunk["rerank_score"] = float(score)

    chunks.sort(key=lambda c: c["rerank_score"], reverse=True)
    return _limit_per_article(chunks, top_k)


def _limit_per_article(chunks: list[dict], top_k: int) -> list[dict]:
    """Take the best chunks in order, skipping articles that had their share."""
    selected: list[dict] = []
    taken: Counter[str] = Counter()

    for chunk in chunks:
        if len(selected) == top_k:
            break
        url = chunk["url"]
        if taken[url] < MAX_CHUNKS_PER_ARTICLE:
            taken[url] += 1
            selected.append(chunk)

    return selected
