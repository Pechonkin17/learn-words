from typing import Annotated

from fastapi import Depends

from vocabulary_api.core.config import Settings
from vocabulary_api.core.dependencies import get_settings
from vocabulary_api.modules.notifications.email import SMTPEmailNotifier


async def get_email_notifier(
    settings: Annotated[Settings, Depends(get_settings)],
) -> SMTPEmailNotifier:
    return SMTPEmailNotifier(settings)
