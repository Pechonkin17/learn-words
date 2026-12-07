from fastapi import Request

from vocabulary_api.core.config import Settings


async def get_settings(request: Request) -> Settings:
    """Return app-lifetime settings; override this dependency in isolated apps."""
    settings = getattr(request.app.state, "settings", None)
    if settings is None:
        raise RuntimeError("Application settings are not initialized")
    return settings
