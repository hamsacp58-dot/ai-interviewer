from fastapi import APIRouter, File, HTTPException, Request, UploadFile

from app.core.config import settings
from app.core.security import generate_id
from app.api.routes.auth import enforce_rate_limit, require_interview_owner
from app.database import connect, json_rows, json_value, utc_now
from app.services.pdf_service import PDFValidationError, extract_pdf_text, validate_pdf_bytes
from app.services.groq_service import GroqServiceError
from app.services.resume_service import analyze_resume

router = APIRouter(prefix="/api/interviews", tags=["resumes"])


@router.post("/{interview_id}/resume")
async def upload_resume(interview_id: str, request: Request, file: UploadFile = File(...)):
    owner_id = require_interview_owner(interview_id, request)
    enforce_rate_limit("resume-upload", owner_id, 5, 3600)
    with connect() as conn:
        row = conn.execute("SELECT id FROM interviews WHERE id = ?", (interview_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Interview session not found.")

    max_bytes = settings.max_resume_size_mb * 1024 * 1024
    data = await file.read(max_bytes + 1)
    try:
        validate_pdf_bytes(data, file.filename or "", max_bytes)
        extracted_text = extract_pdf_text(data)
        summary = analyze_resume(extracted_text)
    except PDFValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except GroqServiceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    resume_id = generate_id()
    now = utc_now()
    with connect() as conn:
        conn.execute(
            """INSERT INTO resumes
               (id, candidate_id, original_filename, extracted_text, structured_summary,
                processing_status, created_at)
               SELECT ?, candidate_id, ?, ?, ?, 'completed', ?
               FROM interviews WHERE id = ?""",
            (
                resume_id,
                file.filename or "resume.pdf",
                extracted_text,
                json_value(summary),
                now,
                interview_id,
            ),
        )
    return {
        "status": "processed",
        "summary": summary,
        "extraction_succeeded": True,
    }


@router.get("/{interview_id}/resume-summary")
def resume_summary(interview_id: str, request: Request):
    require_interview_owner(interview_id, request)
    with connect() as conn:
        row = conn.execute(
            """SELECT r.structured_summary, r.processing_status
               FROM resumes r
               JOIN interviews i ON i.candidate_id = r.candidate_id
               WHERE i.id = ?
               ORDER BY r.created_at DESC LIMIT 1""",
            (interview_id,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Resume not found.")
    return {
        "status": row["processing_status"],
        "summary": json_rows(row["structured_summary"]),
    }
