from dataclasses import dataclass
from typing import Optional


@dataclass
class Interview:
    id: str
    candidate_id: str
    mode: str
    status: str
    question_count: int
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
