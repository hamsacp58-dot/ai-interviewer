from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes.candidates import router as candidates_router
from app.api.routes.interviews import router as interviews_router
from app.api.routes.reports import router as reports_router
from app.api.routes.resumes import router as resumes_router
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


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "groq_configured": bool(settings.groq_api_key),
        "video_configured": is_video_configured(),
    }


@app.delete("/api/interviews/{interview_id}")
def delete_interview(interview_id: str):
    with connect() as conn:
        interview = conn.execute("SELECT id FROM interviews WHERE id=?", (interview_id,)).fetchone()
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
    index_file = frontend / "index.html"
    if not index_file.exists():
        raise HTTPException(status_code=404, detail="Frontend not built.")
    return FileResponse(index_file)
