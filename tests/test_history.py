from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.security import generate_id
from app.database import connect, json_value, utc_now
from app.main import app


def _create_account(email: str) -> TestClient:
    account = TestClient(app)
    response = account.post(
        "/api/auth/signup",
        json={"name": "History User", "email": email, "password": "Practice-Password-123"},
    )
    assert response.status_code == 200
    return account


def test_account_can_retrieve_its_reports_after_relogin(monkeypatch):
    monkeypatch.setattr(settings, "auth_email_verification_required", False)
    owner_email = f"history-{uuid4().hex}@example.test"
    owner = _create_account(owner_email)
    other = _create_account(f"other-history-{uuid4().hex}@example.test")

    created = owner.post(
        "/api/candidates",
        json={"name": "History User", "target_role": "Python Developer"},
    )
    assert created.status_code == 200
    interview_id = created.json()["interview_id"]
    report = {
        "candidate_name": "History User",
        "target_role": "Python Developer",
        "interview_date": utc_now(),
        "interview_mode": "text",
        "answered_count": 1,
        "planned_question_count": 1,
        "overall_score": 82.5,
        "category_scores": {},
        "strengths": [],
        "areas_to_improve": [],
        "question_feedback": [],
        "feedback_disclaimer": "Practice feedback only.",
        "score_disclaimer": "Not an employability assessment.",
    }
    created_at = utc_now()
    with connect() as conn:
        conn.execute(
            "UPDATE interviews SET status = 'completed' WHERE id = ?",
            (interview_id,),
        )
        conn.execute(
            """INSERT INTO reports
               (id, interview_id, overall_score, category_scores, strengths, improvements,
                report_json, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                generate_id(),
                interview_id,
                report["overall_score"],
                json_value(report["category_scores"]),
                json_value(report["strengths"]),
                json_value(report["areas_to_improve"]),
                json_value(report),
                created_at,
            ),
        )

    assert other.get("/api/interviews/history").json() == {"interviews": []}
    assert other.get(f"/api/interviews/{interview_id}/report").status_code == 404
    assert owner.post("/api/auth/logout").status_code == 200
    assert owner.get("/api/auth/me").status_code == 401
    assert owner.post(
        "/api/auth/login",
        json={"email": owner_email, "password": "Practice-Password-123"},
    ).status_code == 200

    history = owner.get("/api/interviews/history")
    assert history.status_code == 200
    assert history.json()["interviews"] == [
        {
            "interview_id": interview_id,
            "candidate_name": "History User",
            "target_role": "Python Developer",
            "overall_score": 82.5,
            "created_at": created_at,
        }
    ]
