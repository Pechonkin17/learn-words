from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from vocabulary_api.core.config import Settings

SessionFactory = async_sessionmaker[AsyncSession]


def create_engine(settings: Settings) -> AsyncEngine:
    """Build the app-owned engine without creating it during module import."""
    return create_async_engine(
        settings.DATABASE_URL.get_secret_value(),
        echo=settings.SQL_ECHO,
        hide_parameters=True,
        pool_pre_ping=True,
        pool_size=3,
        max_overflow=2,
        pool_timeout=30,
    )


def create_session_factory(engine: AsyncEngine) -> SessionFactory:
    """Build the factory used to create one async session per request."""
    return async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )


def get_session_factory(request: Request) -> SessionFactory:
    """Resolve the app-owned session factory through an overrideable boundary."""
    session_factory = getattr(request.app.state, "session_factory", None)
    if session_factory is None:
        raise RuntimeError("Database session factory is not initialized")
    return session_factory


async def get_session(
    session_factory: Annotated[SessionFactory, Depends(get_session_factory)],
) -> AsyncIterator[AsyncSession]:
    """Provide and close a request-scoped session."""
    async with session_factory() as session:
        yield session
