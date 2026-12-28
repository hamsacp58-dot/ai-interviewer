from dataclasses import dataclass
from typing import Any


@dataclass
class Report:
    id: str
    interview_id: str
    overall_score: float
    report_json: dict[str, Any]
