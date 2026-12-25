import pytest

from shared.errors import MissingConfigError
from shared.settings import load_settings


def test_loads_api_key_from_environment() -> None:
    settings = load_settings({"SARVAM_API_KEY": "test-key"})
    assert settings.sarvam_api_key == "test-key"


def test_blank_api_key_is_missing() -> None:
    with pytest.raises(MissingConfigError, match="SARVAM_API_KEY"):
        load_settings({"SARVAM_API_KEY": "   "})


def test_absent_api_key_is_missing() -> None:
    with pytest.raises(MissingConfigError):
        load_settings({})
