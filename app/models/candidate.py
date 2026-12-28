from dataclasses import dataclass
from datetime import datetime


@dataclass
class Candidate:
    id: str
    name: str
    target_role: str
    created_at: datetime
