import sqlite3
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes.candidates import router as candidates_router
from app.api.routes.interviews import router as interviews_router
from app.api.routes.reports import router as reports_router
from app.api.routes.resumes import router as resumes_router
from app.api.routes.auth import (
    create_demo_session,
    get_session_user,
    require_interview_owner,
    router as auth_router,
)
from app.core.config import settings
from app.database import connect, init_db
from app.services.video_service import is_video_configured

init_db()

app = FastAPI(
    title="AI Interviewer",
    description="Resume-aware mock interview platform",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.cors_origins.split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(candidates_router)
app.include_router(resumes_router)
app.include_router(interviews_router)
app.include_router(reports_router)
app.include_router(auth_router)


@app.get("/api/health")
def health():
    try:
        with connect() as conn:
            conn.execute("SELECT 1")
    except sqlite3.Error as exc:
        raise HTTPException(status_code=503, detail="Database unavailable.") from exc
    return {
        "status": "ok",
        "groq_configured": bool(settings.groq_api_key),
        "video_configured": is_video_configured(),
    }


@app.delete("/api/interviews/{interview_id}")
def delete_interview(interview_id: str, request: Request):
    owner_id = require_interview_owner(interview_id, request)
    with connect() as conn:
        interview = conn.execute(
            """SELECT i.id FROM interviews i
               JOIN candidates c ON c.id = i.candidate_id
               WHERE i.id = ? AND c.owner_id = ?""",
            (interview_id, owner_id),
        ).fetchone()
        if not interview:
            raise HTTPException(status_code=404, detail="Interview session not found.")
        candidate = conn.execute(
            "SELECT candidate_id FROM interviews WHERE id=?", (interview_id,)
        ).fetchone()
        conn.execute("DELETE FROM reports WHERE interview_id=?", (interview_id,))
        conn.execute(
            "DELETE FROM resumes WHERE candidate_id=?",
            (candidate["candidate_id"],),
        )
        conn.execute("DELETE FROM interviews WHERE id=?", (interview_id,))
        conn.execute("DELETE FROM candidates WHERE id=?", (candidate["candidate_id"],))
    return {"status": "deleted"}


frontend = Path(__file__).resolve().parent.parent / "frontend"
if frontend.exists():
    app.mount("/assets", StaticFiles(directory=frontend), name="assets")


@app.get("/")
def index():
    landing_file = frontend / "landing.html"
    if not landing_file.exists():
        raise HTTPException(status_code=404, detail="Landing page not built.")
    return FileResponse(landing_file)


@app.get("/dashboard")
def dashboard(request: Request):
    if not get_session_user(request):
        return RedirectResponse(url="/login", status_code=303)
    index_file = frontend / "index.html"
    if not index_file.exists():
        raise HTTPException(status_code=404, detail="Frontend not built.")
    return FileResponse(index_file)


@app.get("/demo")
def demo(request: Request):
    if get_session_user(request):
        return RedirectResponse(url="/dashboard", status_code=303)
    index_file = frontend / "index.html"
    if not index_file.exists():
        raise HTTPException(status_code=404, detail="Frontend not built.")
    page = FileResponse(index_file)
    create_demo_session(request, page)
    return page


@app.get("/login")
def login_page():
    login_file = frontend / "login.html"
    if not login_file.exists():
        raise HTTPException(status_code=404, detail="Login page not built.")
    return FileResponse(login_file)


@app.get("/signup")
def signup_page():
    signup_file = frontend / "signup.html"
    if not signup_file.exists():
        raise HTTPException(status_code=404, detail="Sign up page not built.")
    return FileResponse(signup_file)


@app.get("/verify-email")
def verify_email_page():
    page = frontend / "verify-email.html"
    if not page.exists():
        raise HTTPException(status_code=404, detail="Email verification page not built.")
    return FileResponse(page)


@app.get("/forgot-password")
def forgot_password_page():
    page = frontend / "password-reset.html"
    if not page.exists():
        raise HTTPException(status_code=404, detail="Password reset page not built.")
    return FileResponse(page)


@app.get("/reset-password")
def reset_password_page():
    page = frontend / "reset-password.html"
    if not page.exists():
        raise HTTPException(status_code=404, detail="Password reset page not built.")
    return FileResponse(page)
