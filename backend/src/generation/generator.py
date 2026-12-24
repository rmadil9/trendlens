import logging
import os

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

logger = logging.getLogger(__name__)

# Gemini speaks the OpenAI chat API at this address, so the openai package is
# only the HTTP client here — no request goes to OpenAI.
BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
MODEL = os.getenv("LLM_MODEL", "gemini-3.5-flash-lite")
# Used when MODEL is out of quota or down; each model has its own allowance.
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
    """Ask MODEL; if its quota is spent or it stays down, ask FALLBACK_MODEL.

    Returns (model_used, response). When both fail, raises ProviderRateLimitError
    if the last one was out of quota, otherwise that model's own error.
    """
    client = _get_client()
    models = list(dict.fromkeys([MODEL, FALLBACK_MODEL]))  # no double try if both are equal

    for model in models:
        try:
            return model, _call_chat_completion(client, model, system_prompt, user_prompt)
        except (RateLimitError, *_RETRYABLE) as e:
            logger.warning("%s cannot answer: %s", model, e)
            last_error = e

    if isinstance(last_error, RateLimitError):
        raise ProviderRateLimitError(f"Generation limit reached for: {models[-1]}") from last_error
    raise last_error


def generate_answer(question: str, chunks: list[dict]) -> tuple[str, str]:
    """Answer the question from `chunks` with Gemini. Returns (model_used, answer)."""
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

    return model, answer
