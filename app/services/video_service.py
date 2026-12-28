import logging
from urllib.parse import quote

from app.core.config import settings

logger = logging.getLogger(__name__)


def is_video_configured() -> bool:
    return bool(settings.beyond_presence_agent_id.strip())


def video_status() -> dict[str, bool | str | None]:
    agent_id = settings.beyond_presence_agent_id.strip()
    configured = bool(agent_id)
    if not configured:
        logger.warning("Video interview unavailable: BEYOND_PRESENCE_AGENT_ID is not configured.")

    return {
        "configured": configured,
        "url": (
            f"https://bey.chat/{quote(agent_id, safe='')}"
            if configured
            else None
        ),
        "message": (
            "Beyond Presence video agent is configured."
            if configured
            else "Video interviews are unavailable right now. Please choose Text Interview "
            "or contact the site owner to configure a Beyond Presence agent."
        ),
    }
