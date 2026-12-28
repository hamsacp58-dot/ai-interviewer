from typing import Any

from pydantic import BaseModel


class ReportResponse(BaseModel):
    interview_id: str
    report: dict[str, Any]
