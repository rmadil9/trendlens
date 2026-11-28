"""Errors shared across pipeline stages."""


class ProviderRateLimitError(Exception):
    """The model provider refused a request because a quota is used up (HTTP 429).

    One type for both embedding and generation, so callers can react to "limit
    reached" without knowing which SDK or HTTP client raised it.
    """
