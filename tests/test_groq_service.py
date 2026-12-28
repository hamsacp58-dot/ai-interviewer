from unittest.mock import Mock

import httpx
import pytest
from groq import NotFoundError

from app.core.config import settings
from app.services.groq_service import GroqService, GroqServiceError


def test_unavailable_model_has_actionable_error(monkeypatch):
    monkeypatch.setattr(settings, "groq_model", "missing-model")
    response = httpx.Response(404, request=httpx.Request("POST", "https://api.groq.com"))
    service = GroqService()
    service.client = Mock()
    service.client.chat.completions.create.side_effect = NotFoundError(
        "model not found",
        response=response,
        body={"error": {"code": "model_not_found"}},
    )

    with pytest.raises(GroqServiceError, match="GROQ_MODEL"):
        service._request_json("system", "user")
