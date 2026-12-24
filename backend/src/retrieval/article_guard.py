"""
Drops articles that carry hidden orders for the AI, using Amazon Bedrock Guardrails.

An extra layer, not a wall: it misses subtle orders, so the prompts also tell the
models to ignore instructions inside articles. If AWS fails, articles pass
unchecked, because an AWS problem must not take the site down.
"""
import logging
import os
from concurrent.futures import ThreadPoolExecutor

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

logger = logging.getLogger(__name__)

GUARDRAIL_ID = os.getenv("GUARDRAIL_ID")  # not set: no checks
GUARDRAIL_VERSION = os.getenv("GUARDRAIL_VERSION", "1")
GUARDRAIL_REGION = os.getenv("GUARDRAIL_REGION", "eu-central-1")

# Dollars per text unit (up to 1,000 characters). https://aws.amazon.com/bedrock/pricing/
PRICE_PER_UNIT = 0.15 / 1000

# A reader is waiting, so a slow check is skipped, not repeated.
_CONFIG = Config(connect_timeout=2, read_timeout=3, retries={"total_max_attempts": 1})
_pool = ThreadPoolExecutor(max_workers=10)  # botocore keeps 10 connections open


def is_enabled() -> bool:
    return bool(GUARDRAIL_ID)


def drop_attacks(chunks: list[dict]) -> tuple[list[dict], float]:
    """Return the chunks that carry no orders for the AI, and what the check cost in dollars."""
    client = _get_client()
    checks = [_pool.submit(_check, client, chunk["text"]) for chunk in chunks]
    safe, units = [], 0
    for chunk, check in zip(chunks, checks):
        try:
            attack, used = check.result()
        except (BotoCoreError, ClientError) as e:
            logger.warning("Article not checked, AWS failed: %s", type(e).__name__)
            attack, used = False, 0
        units += used
        if attack:
            logger.warning("Dropped an article with hidden orders: %s", chunk["url"])
        else:
            safe.append(chunk)
    return safe, units * PRICE_PER_UNIT


def _check(client, text: str) -> tuple[bool, int]:
    """Return (is it an attack, text units AWS charged for)."""
    response = client.apply_guardrail(
        guardrailIdentifier=GUARDRAIL_ID,
        guardrailVersion=GUARDRAIL_VERSION,
        source="INPUT",
        content=[{"text": {"text": text}}],
    )
    return response["action"] == "GUARDRAIL_INTERVENED", response["usage"]["contentPolicyUnits"]


_client = None


def _get_client():
    global _client
    if _client is None:
        _client = boto3.client("bedrock-runtime", region_name=GUARDRAIL_REGION, config=_CONFIG)
    return _client
