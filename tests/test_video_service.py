from app.core.config import settings
from app.services.video_service import video_status


def test_video_requires_a_managed_agent_id(monkeypatch):
    monkeypatch.setattr(settings, "beyond_presence_agent_id", "")

    status = video_status()

    assert status["configured"] is False
    assert status["url"] is None
    assert "unavailable right now" in status["message"]
    assert "Text Interview" in status["message"]


def test_video_uses_the_managed_agent_url_without_an_api_key(monkeypatch):
    monkeypatch.setattr(settings, "beyond_presence_agent_id", "agent-123")

    status = video_status()

    assert status["configured"] is True
    assert status["url"] == "https://bey.chat/agent-123"
