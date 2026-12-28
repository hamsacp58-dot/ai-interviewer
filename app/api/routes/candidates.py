from fastapi import APIRouter

from app.core.config import settings
from app.core.security import generate_id
from app.database import connect, utc_now
from app.schemas.candidate import CandidateCreate

router = APIRouter(prefix="/api/candidates", tags=["candidates"])


@router.post("")
def create_candidate(payload: CandidateCreate):
    candidate_id = generate_id()
    interview_id = generate_id()
    now = utc_now()

    with connect() as conn:
        conn.execute(
            "INSERT INTO candidates (id, name, target_role, created_at) VALUES (?, ?, ?, ?)",
            (candidate_id, payload.name, payload.target_role, now),
        )
        conn.execute(
            """INSERT INTO interviews
               (id, candidate_id, mode, status, question_count, questions, conversation, answers,
                started_at, completed_at, ended_early)
               VALUES (?, ?, 'text', 'created', ?, '[]', '[]', '[]', NULL, NULL, 0)""",
            (interview_id, candidate_id, settings.max_interview_questions),
        )
    return {"interview_id": interview_id, "status": "created"}
