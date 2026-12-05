from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncEngine

from vocabulary_api.api.routes.health import router as health_router
from vocabulary_api.core.config import load_settings
from vocabulary_api.db.runtime import create_engine, create_session_factory


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    engine: AsyncEngine | None = None
    try:
        settings = load_settings()
        engine = create_engine(settings)
        app.state.settings = settings
        app.state.engine = engine
        app.state.session_factory = create_session_factory(engine)
        yield
    finally:
        if engine is not None:
            await engine.dispose()


app = FastAPI(
    title="Vocabulary API",
    version="0.1.0",
    lifespan=lifespan,
)
app.include_router(health_router)
