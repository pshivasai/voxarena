"""The evaluation report: what the user sees after a discussion."""

from datetime import datetime

from pydantic import BaseModel, Field


class Evidence(BaseModel):
    line: int
    """Transcript index of the quoted line."""
    quote: str


class MetricScore(BaseModel):
    key: str
    label: str
    score: int = Field(ge=0, le=10)
    explanation: str
    evidence: list[Evidence] = Field(default_factory=list)
    suggestion: str


class ParticipantStats(BaseModel):
    participant_id: str
    name: str
    turns: int
    words: int
    talk_time_s: float
    talk_share: float
    """Fraction of all talk time, 0 to 1."""
    words_per_minute: float
    filler_count: int
    fillers_per_100_words: float
    interruptions_made: int
    times_interrupted: int
    spoke_first: bool


class AgentReview(BaseModel):
    agent_id: str
    name: str
    scores: dict[str, int]
    note: str


class RankEntry(BaseModel):
    participant_id: str
    name: str
    score: float
    reason: str


class Report(BaseModel):
    generated_at: datetime
    ai_available: bool
    """False if the AI evaluation failed and only measured stats are available."""
    overall_score: float | None
    summary: str
    strengths: list[str] = Field(default_factory=list)
    improvements: list[str] = Field(default_factory=list)
    metrics: list[MetricScore] = Field(default_factory=list)
    stats: list[ParticipantStats] = Field(default_factory=list)
    agent_reviews: list[AgentReview] = Field(default_factory=list)
    ranking: list[RankEntry] = Field(default_factory=list)
