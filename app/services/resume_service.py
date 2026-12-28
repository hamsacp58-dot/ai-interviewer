from typing import Any

from app.services.groq_service import GroqService


def normalize_resume_summary(summary: dict[str, Any]) -> dict[str, Any]:
    keys = ["skills", "education", "experience", "projects", "certifications", "accomplishments"]
    normalized = {}
    for key in keys:
        value = summary.get(key, [])
        if value is None:
            normalized[key] = []
        elif isinstance(value, list):
            normalized[key] = value
        else:
            normalized[key] = [value]
    return normalized


def analyze_resume(extracted_text: str) -> dict[str, Any]:
    result = GroqService().analyze_resume(extracted_text)
    return normalize_resume_summary(result)
