"""Loads presets, personalities, styles, voices and drafting budget from YAML."""

from functools import cache
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field

DATA_DIR = Path(__file__).parent / "data"

PresetName = Literal["beginner", "intermediate", "advanced"]
PersonalityName = Literal["assertive", "aggressive", "passive", "neutral"]
StyleName = Literal["diplomatic"]


class PresetSpec(BaseModel):
    label: str
    knowledge: str
    reasoning: str
    argument_quality: str
    draft_instruction: str
    continue_instruction: str
    draft_max_tokens: int = Field(gt=0)
    turn_max_tokens: int = Field(gt=0)
    base_participation: float = Field(ge=0, le=1)


class PersonalitySpec(BaseModel):
    label: str
    instruction: str
    participation_shift: float = Field(ge=-1, le=1)


class StyleWeights(BaseModel):
    urge: float
    aggression: float
    participation: float
    time_since_spoke: float
    floor_share: float


class StyleSpec(BaseModel):
    label: str
    weights: StyleWeights
    floor_window_s: float = Field(gt=0)
    min_urge_to_speak: float = Field(ge=0, le=1)
    human_always_wins: bool
    silence_before_moderator_s: float = Field(gt=0)
    turn_gap_s: float = Field(ge=0)
    interrupt_min_speech_s: float = Field(ge=0)
    interrupt_min_words: int = Field(ge=1)


class Voice(BaseModel):
    voice: str
    name: str


class VoiceCatalog(BaseModel):
    moderator: Voice
    agents: list[Voice] = Field(min_length=3)


class DraftingSpec(BaseModel):
    fast_model: str
    min_interval_s: float = Field(ge=0)
    max_full_drafts: int = Field(ge=1)
    recent_utterances: int = Field(ge=1)
    urge_max_tokens: int = Field(gt=0)


class ModerationSpec(BaseModel):
    min_gap_s: float = Field(ge=0)
    quiet_after_s: float = Field(gt=0)
    hog_share: float = Field(gt=0, le=1)
    hog_min_speakers: int = Field(ge=2)
    hog_min_speaking_s: float = Field(ge=0)
    invite_wait_s: float = Field(ge=0)
    wrap_up_warning_s: float = Field(ge=0)
    closing_grace_s: float = Field(ge=0)
    model: str


class Catalog(BaseModel):
    presets: dict[PresetName, PresetSpec]
    personalities: dict[PersonalityName, PersonalitySpec]
    styles: dict[StyleName, StyleSpec]
    voices: VoiceCatalog
    drafting: DraftingSpec
    moderation: ModerationSpec


def _read(name: str) -> Any:
    return yaml.safe_load((DATA_DIR / f"{name}.yaml").read_text())


@cache
def load_catalog() -> Catalog:
    return Catalog(
        presets=_read("presets"),
        personalities=_read("personalities"),
        styles=_read("styles"),
        voices=_read("voices"),
        drafting=_read("drafting"),
        moderation=_read("moderation"),
    )
