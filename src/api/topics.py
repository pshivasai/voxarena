"""Routes the setup screen needs: the configurable options and topic generation."""

from typing import get_args

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from api.services import Services
from config.catalog import load_catalog
from config.session import SessionRequest
from shared.topic import Difficulty, Topic, TopicKind
from topics.generator import TopicGenerator, list_categories

router = APIRouter(prefix="/api")


class Option(BaseModel):
    id: str
    label: str


class Options(BaseModel):
    categories: list[Option]
    presets: list[Option]
    personalities: list[Option]
    durations: list[int]
    max_agents: int


class TopicRequest(BaseModel):
    category: str
    difficulty: Difficulty = "medium"
    kind: TopicKind = "binary"


@router.get("/options")
async def options() -> Options:
    catalog = load_catalog()
    agents_field = SessionRequest.model_fields["agents"]
    max_agents = next(m.max_length for m in agents_field.metadata if hasattr(m, "max_length"))
    return Options(
        categories=[Option(id=c.id, label=c.label) for c in list_categories()],
        presets=[Option(id=k, label=v.label) for k, v in catalog.presets.items()],
        personalities=[Option(id=k, label=v.label) for k, v in catalog.personalities.items()],
        durations=list(get_args(SessionRequest.model_fields["duration_minutes"].annotation)),
        max_agents=max_agents,
    )


@router.post("/topics/generate")
async def generate_topic(body: TopicRequest, request: Request) -> Topic:
    services: Services = request.app.state.services()
    try:
        return await TopicGenerator(services.llm).generate(
            body.category, body.difficulty, body.kind
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
