from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from vocabulary_api.api.routes.health import router as health_router
from vocabulary_api.db.base import engine


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    try:
        yield
    finally:
        await engine.dispose()


app = FastAPI(
    title="Vocabulary API",
    version="0.1.0",
    lifespan=lifespan,
)
app.include_router(health_router)
