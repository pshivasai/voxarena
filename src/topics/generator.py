"""AI topic generator with validation, retries and a curated fallback."""

import json
import random
import re
from functools import cache
from pathlib import Path

import yaml
from pydantic import BaseModel, ValidationError

from shared.errors import ProviderError
from shared.llm import ChatMessage, LLMClient
from shared.prompts import render
from shared.topic import Difficulty, Topic, TopicKind

HERE = Path(__file__).parent
MODEL = "sarvam-105b-conversations"
"""Live test: 4/4 good topics in ~0.2 s; sarvam-105b gave 4/4 junk ("Discussion Topic Template")."""
MAX_ATTEMPTS = 3
_LABEL_PREFIX = re.compile(r"^(discussion\s+)?topic(\s*\d+)?\s*[:\-]\s*", re.IGNORECASE)
_PLACEHOLDER_WORDS = ("template", "topic for group discussion", "...")

_DIFFICULTY_HINTS: dict[Difficulty, str] = {
    "easy": "familiar to any college student",
    "medium": "needs some general awareness",
    "hard": "nuanced, needs real knowledge and careful reasoning",
}
_KIND_HINTS: dict[TopicKind, str] = {
    "binary": "a clear statement people can argue for or against",
    "open": "an open-ended question or theme with many angles, not a yes/no statement",
}
_SCHEMA = {
    "type": "object",
    "properties": {"title": {"type": "string"}},
    "required": ["title"],
}


class Category(BaseModel):
    id: str
    label: str
    binary: list[str]
    open: list[str]


@cache
def list_categories() -> tuple[Category, ...]:
    data = yaml.safe_load((HERE / "data" / "topics.yaml").read_text())
    return tuple(Category(**c) for c in data["categories"])


def custom_topic(title: str, kind: TopicKind) -> Topic:
    """A topic the user typed. Raises ValueError if the title is unusable."""
    try:
        return Topic(title=title.strip(), category="custom", kind=kind)
    except ValidationError as exc:
        raise ValueError("Topic must be between 5 and 200 characters.") from exc


class TopicGenerator:
    def __init__(self, llm: LLMClient, rng: random.Random | None = None) -> None:
        self._llm = llm
        self._rng = rng or random.Random()

    async def generate(self, category_id: str, difficulty: Difficulty, kind: TopicKind) -> Topic:
        category = _find_category(category_id)
        prompt = render(
            HERE / "prompts" / "generate.md",
            category=category.label,
            difficulty=difficulty,
            difficulty_hint=_DIFFICULTY_HINTS[difficulty],
            kind_hint=_KIND_HINTS[kind],
        )
        for _ in range(MAX_ATTEMPTS):
            title = await self._ask(prompt)
            if title:
                return Topic(title=title, category=category.id, kind=kind, difficulty=difficulty)
        return self._fallback(category, kind, difficulty)

    async def _ask(self, prompt: str) -> str | None:
        try:
            reply = await self._llm.complete(
                [ChatMessage(role="user", content=prompt)],
                model=MODEL,
                max_tokens=2000,
                json_schema=("topic", _SCHEMA),
            )
        except ProviderError:
            return None
        return _valid_title(reply)

    def _fallback(self, category: Category, kind: TopicKind, difficulty: Difficulty) -> Topic:
        title = self._rng.choice(category.binary if kind == "binary" else category.open)
        return Topic(title=title, category=category.id, kind=kind, difficulty=difficulty)


def _find_category(category_id: str) -> Category:
    for category in list_categories():
        if category.id == category_id:
            return category
    raise ValueError(f"Unknown topic category: {category_id}")


def _valid_title(reply: str) -> str | None:
    try:
        title = json.loads(reply).get("title", "")
    except (json.JSONDecodeError, AttributeError):
        return None
    title = _LABEL_PREFIX.sub("", str(title).strip().strip('"')).strip()
    if len(title) < 10 or len(title) > 200:
        return None
    if any(word in title.lower() for word in _PLACEHOLDER_WORDS):
        return None
    return title
