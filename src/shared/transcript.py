"""The discussion transcript: who said what, and when (seconds from session start)."""

from collections.abc import Mapping, Sequence

from pydantic import BaseModel


class Utterance(BaseModel):
    speaker_id: str
    text: str
    start_s: float
    end_s: float
    interrupted: bool = False


class Transcript:
    def __init__(self) -> None:
        self._utterances: list[Utterance] = []

    def add(self, utterance: Utterance) -> int:
        """Append and return the utterance's index."""
        self._utterances.append(utterance)
        return len(self._utterances) - 1

    def replace(self, index: int, utterance: Utterance) -> None:
        self._utterances[index] = utterance

    @property
    def utterances(self) -> tuple[Utterance, ...]:
        return tuple(self._utterances)

    def __len__(self) -> int:
        return len(self._utterances)

    def last(self) -> Utterance | None:
        return self._utterances[-1] if self._utterances else None

    def recent(self, max_utterances: int) -> list[Utterance]:
        return self._utterances[-max_utterances:] if max_utterances > 0 else []

    def last_spoke_at(self, speaker_id: str) -> float | None:
        ends = [u.end_s for u in self._utterances if u.speaker_id == speaker_id]
        return max(ends) if ends else None

    def speaking_time(self, speaker_id: str, since_s: float) -> float:
        return sum(_overlap(u, since_s) for u in self._utterances if u.speaker_id == speaker_id)

    def total_speaking_time(self, since_s: float) -> float:
        return sum(_overlap(u, since_s) for u in self._utterances)


def _overlap(utterance: Utterance, since_s: float) -> float:
    return max(0.0, utterance.end_s - max(utterance.start_s, since_s))


def format_for_prompt(utterances: Sequence[Utterance], names: Mapping[str, str]) -> str:
    if not utterances:
        return "(no one has spoken yet)"
    return "\n".join(
        f"{names.get(u.speaker_id, u.speaker_id)}: {u.text}"
        + (" [cut off]" if u.interrupted else "")
        for u in utterances
    )
