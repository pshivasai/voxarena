"""Shared helpers for Sarvam adapters: client creation and error mapping."""

from sarvamai import AsyncSarvamAI

from shared.errors import (
    OutOfCreditsError,
    ProviderAuthError,
    ProviderError,
    RateLimitedError,
)
from shared.settings import Settings

_ERRORS_BY_STATUS: dict[int, type[ProviderError]] = {
    401: ProviderAuthError,
    402: OutOfCreditsError,
    403: ProviderAuthError,
    429: RateLimitedError,
}


def make_client(settings: Settings) -> AsyncSarvamAI:
    return AsyncSarvamAI(api_subscription_key=settings.sarvam_api_key)


def to_provider_error(exc: BaseException) -> ProviderError:
    """Translate any SDK or network exception into a ProviderError subclass."""
    if isinstance(exc, ProviderError):
        return exc
    status = getattr(exc, "status_code", None)
    error_type = ProviderError
    if isinstance(status, int):
        error_type = _ERRORS_BY_STATUS.get(status, ProviderError)
    detail = str(exc) or type(exc).__name__
    return error_type(f"Sarvam call failed ({status or type(exc).__name__}): {detail}")
