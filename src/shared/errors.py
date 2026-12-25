"""Provider-neutral errors. Callers handle these instead of SDK exceptions."""


class MissingConfigError(RuntimeError):
    """A required setting (such as an API key) is not configured."""


class ProviderError(RuntimeError):
    """An external AI service (LLM, STT, TTS) failed."""


class RateLimitedError(ProviderError):
    """The provider rejected the call for exceeding its rate limit (HTTP 429)."""


class OutOfCreditsError(ProviderError):
    """The provider account has no credits left (HTTP 402)."""


class ProviderAuthError(ProviderError):
    """The API key is missing or invalid (HTTP 401/403)."""
