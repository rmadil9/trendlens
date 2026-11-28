import logging
import os
from datetime import datetime, timezone

from openai import (
    OpenAI,
    APIConnectionError,
    APITimeoutError,
    InternalServerError,
    RateLimitError,
)
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from src.errors import ProviderRateLimitError
from src.generation.prompt import build_prompt
from src.retrieval.sources import dedupe_sources

logger = logging.getLogger(__name__)

# Gemini speaks the OpenAI chat API at this address, so the openai package is
# only the HTTP client here — no request goes to OpenAI.
BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
MODEL = os.getenv("LLM_MODEL", "gemini-3.5-flash-lite")
# Used when MODEL's quota is spent; each model has its own allowance.
FALLBACK_MODEL = os.getenv("LLM_FALLBACK_MODEL", "gemini-3.1-flash-lite")
TEMPERATURE = 0.2   # low = more faithful to context, less creative invention
# The model's hidden "thinking" counts against this cap too, so it is far above
# the length of an answer. REASONING_EFFORT keeps that thinking short.
MAX_TOKENS = 4096
REASONING_EFFORT = "low"
TIMEOUT_SECONDS = 60

# Retry only on transient failures (timeouts, connection drops, 5xx) — not
# RateLimitError, since rate-limit windows (per-minute quotas) reset on a
# timescale far longer than our max ~10s backoff would cover (a 429 switches to
# the fallback model instead), and not 4xx like bad requests or auth errors,
# which won't succeed on retry either.
_RETRYABLE = (APITimeoutError, APIConnectionError, InternalServerError)


_client: OpenAI | None = None


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        api_key = os.getenv("GEMINI_API_KEY")
        # Checked explicitly: given no key, the openai package would pick up
        # OPENAI_API_KEY from the environment and send it to Google.
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is not set")
        # max_retries=0: the package retries 429s on its own by default, which
        # would delay the fallback and spend extra quota. tenacity handles retries.
        _client = OpenAI(
            api_key=api_key, base_url=BASE_URL, max_retries=0, timeout=TIMEOUT_SECONDS
        )
    return _client


@retry(
    retry=retry_if_exception_type(_RETRYABLE),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    reraise=True,
)
def _call_chat_completion(client: OpenAI, model: str, system_prompt: str, user_prompt: str):
    return client.chat.completions.create(
        model=model,
        temperature=TEMPERATURE,
        max_tokens=MAX_TOKENS,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user",   "content": user_prompt},
        ],
        # extra_body: the pinned openai version has no reasoning_effort argument.
        extra_body={"reasoning_effort": REASONING_EFFORT},
    )


def _complete_with_fallback(system_prompt: str, user_prompt: str):
    """Ask MODEL; if its quota is spent, ask FALLBACK_MODEL the same thing.

    Returns (model_used, response). Raises ProviderRateLimitError when every
    model refuses.
    """
    client = _get_client()
    models = list(dict.fromkeys([MODEL, FALLBACK_MODEL]))  # no double try if both are equal

    for model in models:
        try:
            return model, _call_chat_completion(client, model, system_prompt, user_prompt)
        except RateLimitError:
            logger.warning("Limit reached for %s", model)

    raise ProviderRateLimitError(f"Generation limit reached for: {', '.join(models)}")


def generate_answer(question: str, chunks: list[dict]) -> str:
    """
    Given a question and retrieved chunks, call the LLM and return
    a cited answer.

    Returns a plain string ready to print or send to the frontend.
    Returns a fallback message if no chunks were retrieved.
    """
    if not chunks:
        return (
            "I don't know based on the available articles. "
            "No articles were found in the selected time window. "
            "Try broadening your query or removing a time constraint."
        )

    system_prompt, user_prompt = build_prompt(chunks, question)

    model, response = _complete_with_fallback(system_prompt, user_prompt)

    choice = response.choices[0]
    answer = (choice.message.content or "").strip()
    if not answer:
        raise RuntimeError(f"{model} returned no text (finish_reason={choice.finish_reason})")
    if choice.finish_reason == "length":
        logger.warning("Answer from %s was cut off at MAX_TOKENS=%d", model, MAX_TOKENS)

    logger.info(
        "Generated answer with %s (%d tokens used — prompt: %d, completion: %d)",
        model,
        response.usage.total_tokens,
        response.usage.prompt_tokens,
        response.usage.completion_tokens,
    )

    return answer


def _assemble_sources(chunks: list[dict]) -> str:
    """
    Render the canonical source list (see dedupe_sources) as printable text
    for the CLI. The API renders the same list as JSON Source objects
    instead (src/api/routes/query.py) — both read from dedupe_sources so
    they can't disagree on which articles were cited.

    Why build from chunks and not from the model's output?
    Parsing the model's cited sources is fragile — it might paraphrase
    a source name or drop one. The chunks are ground truth: if a chunk
    was retrieved, its source is real. We list all retrieved sources and
    let the model's inline citations connect claims to them.
    """
    lines = ["**Sources:**"]

    for i, s in enumerate(dedupe_sources(chunks), start=1):
        date_str = datetime.fromtimestamp(s["published_at"], tz=timezone.utc).strftime("%Y-%m-%d")
        lines.append(f"[{i}] {s['source']} — {s['title']} ({date_str})\n    {s['url']}")

    return "\n".join(lines)
