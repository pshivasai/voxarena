"""FastAPI entry point. Routes stay thin: no business logic here."""

from fastapi import FastAPI

app = FastAPI(title="VoxArena")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
