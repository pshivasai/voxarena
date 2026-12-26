"""Splits streamed LLM text into speakable phrases (sentences) for TTS."""

import re

_ABBREVIATIONS = {"mr", "mrs", "ms", "dr", "prof", "vs", "etc", "e.g", "i.e", "u.s", "u.k", "st"}
_SENTENCE_END = re.compile(r"[.!?]+[\"')\]]*(?=\s)")
TAIL_ALLOWANCE = 25
"""A sentence may run this far past the limit rather than leave a tiny dangling tail."""


class PhraseSplitter:
    def __init__(self, max_chars: int = 80, first_max_chars: int | None = None) -> None:
        """Phrases stay under `max_chars` (split at a comma or space if needed).

        `first_max_chars` caps only the first phrase, so a turn's audio can start sooner.
        """
        self._max_chars = max_chars
        self._first_max_chars = first_max_chars
        self._emitted = False
        self._buffer = ""

    def feed(self, text: str) -> list[str]:
        self._buffer += text
        phrases: list[str] = []
        while phrase := self._next_phrase():
            phrases.append(phrase)
        return phrases

    def flush(self) -> list[str]:
        remainder, self._buffer = self._buffer.strip(), ""
        return [remainder] if remainder else []

    def _next_phrase(self) -> str | None:
        limit = self._limit()
        end = self._sentence_end()
        if end is not None and end <= limit + TAIL_ALLOWANCE:
            return self._cut(end)
        if len(self._buffer) > limit:
            return self._cut(_soft_break(self._buffer, limit))
        return None

    def _limit(self) -> int:
        if not self._emitted and self._first_max_chars is not None:
            return self._first_max_chars
        return self._max_chars

    def _sentence_end(self) -> int | None:
        for match in _SENTENCE_END.finditer(self._buffer):
            if not _ends_with_abbreviation(self._buffer[: match.start()]):
                return match.end()
        return None

    def _cut(self, end: int) -> str | None:
        phrase, self._buffer = self._buffer[:end].strip(), self._buffer[end:].lstrip()
        if phrase:
            self._emitted = True
        return phrase or None


def _ends_with_abbreviation(text: str) -> bool:
    words = text.split()
    return bool(words) and words[-1].lower().rstrip(".") in _ABBREVIATIONS


def _soft_break(text: str, limit: int) -> int:
    window = text[:limit]
    for mark in (", ", "; ", " "):
        index = window.rfind(mark)
        if index > 0:
            return index + len(mark.rstrip())
    return limit


def split_phrases(text: str, first_max_chars: int | None = None) -> list[str]:
    """Split complete text into phrases."""
    splitter = PhraseSplitter(first_max_chars=first_max_chars)
    return splitter.feed(text) + splitter.flush()
