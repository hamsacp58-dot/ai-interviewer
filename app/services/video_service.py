from urllib.parse import quote

from app.core.config import settings


def video_status() -> dict[str, bool | str | None]:
    configured = bool(settings.beyond_presence_api_key and settings.beyond_presence_agent_id)
    return {
        "configured": configured,
        "url": (
            f"https://bey.chat/{quote(settings.beyond_presence_agent_id, safe='')}"
            if configured
            else None
        ),
        "message": (
            "Beyond Presence video agent is configured."
            if configured
            else "Video interview needs BEYOND_PRESENCE_API_KEY and BEYOND_PRESENCE_AGENT_ID. "
            "Configure a Managed Agent in Beyond Presence or continue in text mode."
        ),
    }
