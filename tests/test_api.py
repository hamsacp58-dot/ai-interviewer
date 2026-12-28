from fastapi.testclient import TestClient

from app.main import app
from app.database import connect, utc_now
from app.core.security import generate_id

client = TestClient(app)


def test_health():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_create_candidate_validation():
    response = client.post("/api/candidates", json={"name": " ", "target_role": "Developer"})
    assert response.status_code == 422


def test_create_candidate():
    response = client.post(
        "/api/candidates",
        json={"name": "Asha", "target_role": "Python Developer"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "created"
    assert body["interview_id"]


def test_video_start_uses_managed_agent_without_text_question_plan(monkeypatch):
    from app.api.routes import interviews as interview_routes

    candidate = client.post(
        "/api/candidates",
        json={"name": "Video Candidate", "target_role": "Developer"},
    ).json()
    with connect() as conn:
        candidate_id = conn.execute(
            "SELECT candidate_id FROM interviews WHERE id=?",
            (candidate["interview_id"],),
        ).fetchone()["candidate_id"]
        conn.execute(
            """INSERT INTO resumes
               (id, candidate_id, original_filename, extracted_text, structured_summary,
                processing_status, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (generate_id(), candidate_id, "resume.pdf", "", "{}", "processed", utc_now()),
        )

    def reject_text_question_plan(*args):
        raise AssertionError("Text question plans should not be generated for video interviews.")

    monkeypatch.setattr(
        interview_routes,
        "video_status",
        lambda: {
            "configured": True,
            "url": "https://bey.chat/agent-123",
            "message": "configured",
        },
    )
    monkeypatch.setattr(interview_routes, "create_question_plan", reject_text_question_plan)
    response = client.post(
        f"/api/interviews/{candidate['interview_id']}/start",
        json={"mode": "video", "question_count": 8, "difficulty": "beginner_to_intermediate"},
    )

    assert response.status_code == 200
    assert response.json()["video_url"] == "https://bey.chat/agent-123"
    assert response.json()["question"] is None
    assert response.json()["progress"]["total"] == 0

    finished = client.post(f"/api/interviews/{candidate['interview_id']}/finish")
    assert finished.status_code == 200
    assert finished.json()["report"] is None
    client.delete(f"/api/interviews/{candidate['interview_id']}")
