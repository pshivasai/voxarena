"""A discussion topic."""

from typing import Literal

from pydantic import BaseModel, Field

TopicKind = Literal["binary", "open"]
"""binary: a statement to argue for or against. open: an open-ended group discussion."""

Difficulty = Literal["easy", "medium", "hard"]


class Topic(BaseModel):
    title: str = Field(min_length=5, max_length=200)
    category: str
    kind: TopicKind
    difficulty: Difficulty = "medium"
