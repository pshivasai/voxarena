"""FastAPI entry point. Routes stay thin: no business logic here."""

import logging
import os
from collections.abc import Callable
from pathlib import Path

from fastapi import FastAPI

from api import sessions, topics, ws
from api.services import Services, sarvam_services
from session.store import SessionStore

DEFAULT_DATA_DIR = Path(os.environ.get("VOXARENA_DATA_DIR", "data/sessions"))


def create_app(services: Services | None = None, data_dir: Path | None = None) -> FastAPI:
    """Build the app. Without `services`, real Sarvam services are created on first use."""
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    app = FastAPI(title="VoxArena")
    app.state.store = SessionStore(data_dir or DEFAULT_DATA_DIR)
    app.state.services = _lazy(services)
    app.include_router(sessions.router)
    app.include_router(topics.router)
    app.include_router(ws.router)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


def _lazy(services: Services | None) -> Callable[[], Services]:
    cache: list[Services] = [services] if services else []

    def get() -> Services:
        if not cache:
            cache.append(sarvam_services())
        return cache[0]

    return get


app = create_app()
