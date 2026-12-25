"""Settings read from the environment."""

import os
from collections.abc import Mapping
from dataclasses import dataclass

from shared.errors import MissingConfigError


@dataclass(frozen=True)
class Settings:
    sarvam_api_key: str


def load_settings(environ: Mapping[str, str] | None = None) -> Settings:
    env = os.environ if environ is None else environ
    api_key = env.get("SARVAM_API_KEY", "").strip()
    if not api_key:
        raise MissingConfigError(
            "SARVAM_API_KEY is not set. Copy .env.example to .env and fill it in."
        )
    return Settings(sarvam_api_key=api_key)
