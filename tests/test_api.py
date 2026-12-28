from fastapi.testclient import TestClient

from app.main import app
from app.database import connect, json_value, utc_now
from app.core.security import generate_id
from app.core.config import settings

client = TestClient(app)


def test_health_reports_video_configuration_without_secrets(monkeypatch):
    monkeypatch.setattr(settings, "beyond_presence_agent_id", "")
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "groq_configured": bool(settings.groq_api_key),
        "video_configured": False,
    }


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


def test_resume_upload_rejects_oversized_file_without_processing():
    candidate = client.post(
        "/api/candidates",
        json={"name": "Size Test", "target_role": "Developer"},
    ).json()
    max_bytes = settings.max_resume_size_mb * 1024 * 1024
    oversized_pdf = b"%PDF-" + b"x" * max_bytes

    try:
        response = client.post(
            f"/api/interviews/{candidate['interview_id']}/resume",
            files={"file": ("large.pdf", oversized_pdf, "application/pdf")},
        )
        assert response.status_code == 400
        assert "size limit" in response.json()["detail"]
    finally:
        client.delete(f"/api/interviews/{candidate['interview_id']}")


def test_report_pdf_escapes_html_like_content():
    candidate = client.post(
        "/api/candidates",
        json={"name": "PDF Test", "target_role": "Developer"},
    ).json()
    interview_id = candidate["interview_id"]
    report = {
        "candidate_name": "<unknown>",
        "target_role": "<script>alert(1)</script>",
        "interview_date": "2026-12-28",
        "interview_mode": "text",
        "overall_score": 80,
        "category_scores": {},
        "strengths": ["<unknown>"],
        "areas_to_improve": ["<unknown>"],
        "question_feedback": [
            {
                "question_id": "<unknown>",
                "question": "<unknown>",
                "score": 4,
                "feedback": "<unknown>",
            }
        ],
        "feedback_disclaimer": "<unknown>",
        "score_disclaimer": "<unknown>",
    }

    with connect() as conn:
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
                utc_now(),
            ),
        )

    try:
        response = client.get(f"/api/interviews/{interview_id}/report/pdf")
        assert response.status_code == 200
        assert response.content.startswith(b"%PDF-")
    finally:
        client.delete(f"/api/interviews/{interview_id}")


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


def test_text_interview_starts_without_video_agent(monkeypatch):
    from app.api.routes import interviews as interview_routes

    monkeypatch.setattr(settings, "beyond_presence_agent_id", "")
    monkeypatch.setattr(
        interview_routes,
        "create_question_plan",
        lambda *args: [{"question_id": "q1", "question": "Describe a project you built."}],
    )
    candidate = client.post(
        "/api/candidates",
        json={"name": "Text Candidate", "target_role": "Developer"},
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

    try:
        response = client.post(
            f"/api/interviews/{candidate['interview_id']}/start",
            json={"mode": "text", "question_count": 8, "difficulty": "beginner_to_intermediate"},
        )

        assert response.status_code == 200
        assert response.json()["mode"] == "text"
        assert response.json()["question"]["question_id"] == "q1"
        assert response.json()["video_url"] is None
    finally:
        client.delete(f"/api/interviews/{candidate['interview_id']}")


def test_video_start_returns_a_friendly_error_when_agent_is_missing(monkeypatch, caplog):
    monkeypatch.setattr(settings, "beyond_presence_agent_id", "")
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

    try:
        with caplog.at_level("WARNING", logger="app.services.video_service"):
            response = client.post(
                f"/api/interviews/{candidate['interview_id']}/start",
                json={"mode": "video", "question_count": 8, "difficulty": "beginner_to_intermediate"},
            )

        assert response.status_code == 409
        assert "choose Text Interview" in response.json()["detail"]
        assert "BEYOND_PRESENCE_AGENT_ID" in caplog.text
    finally:
        client.delete(f"/api/interviews/{candidate['interview_id']}")
