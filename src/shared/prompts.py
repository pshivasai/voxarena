"""Prompt templates live in each module's prompts/ folder as Markdown with $placeholders."""

from functools import cache
from pathlib import Path
from string import Template


@cache
def _load(path: Path) -> Template:
    return Template(path.read_text().strip())


def render(path: Path, **values: object) -> str:
    """Fill a template. Raises KeyError if a placeholder has no value."""
    return _load(path).substitute({k: str(v) for k, v in values.items()})
