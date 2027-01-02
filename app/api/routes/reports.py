import io
from xml.sax.saxutils import escape

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from app.api.routes.auth import require_interview_owner
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from app.database import connect, json_rows

router = APIRouter(prefix="/api/interviews", tags=["reports"])


@router.get("/{interview_id}/report")
def get_report(interview_id: str, request: Request):
    require_interview_owner(interview_id, request)
    with connect() as conn:
        row = conn.execute(
            "SELECT report_json FROM reports WHERE interview_id=? ORDER BY created_at DESC LIMIT 1",
            (interview_id,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Report not generated yet.")
    return {"interview_id": interview_id, "report": json_rows(row["report_json"])}


@router.get("/{interview_id}/report/pdf")
def download_pdf(interview_id: str, request: Request):
    require_interview_owner(interview_id, request)
    with connect() as conn:
        row = conn.execute(
            "SELECT report_json FROM reports WHERE interview_id=? ORDER BY created_at DESC LIMIT 1",
            (interview_id,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Report not generated yet.")
    report = json_rows(row["report_json"])

    buffer = io.BytesIO()
    document = SimpleDocTemplate(buffer, pagesize=A4)
    styles = getSampleStyleSheet()
    story = [
        Paragraph("AI Interviewer - Practice Report", styles["Title"]),
        Spacer(1, 12),
        Paragraph(f"<b>Candidate:</b> {escape(str(report['candidate_name']))}", styles["BodyText"]),
        Paragraph(f"<b>Target role:</b> {escape(str(report['target_role']))}", styles["BodyText"]),
        Paragraph(f"<b>Date:</b> {escape(str(report['interview_date']))}", styles["BodyText"]),
        Paragraph(f"<b>Mode:</b> {escape(str(report['interview_mode']))}", styles["BodyText"]),
        Paragraph(f"<b>Overall score:</b> {report['overall_score']} / 100", styles["Heading2"]),
    ]

    story.append(Paragraph("Category scores", styles["Heading2"]))
    for key, value in report["category_scores"].items():
        text = "Not assessed"
        if value["status"] == "assessed":
            text = f"{value['score']}%"
        story.append(Paragraph(f"{escape(key.replace('_', ' ').title())}: {escape(text)}", styles["BodyText"]))

    story.append(Paragraph("Strengths", styles["Heading2"]))
    for item in report["strengths"]:
        story.append(Paragraph(f"- {escape(str(item))}", styles["BodyText"]))
    story.append(Paragraph("Areas to improve", styles["Heading2"]))
    for item in report["areas_to_improve"]:
        story.append(Paragraph(f"- {escape(str(item))}", styles["BodyText"]))
    story.append(Paragraph("Skills to develop", styles["Heading2"]))
    for item in report.get("missing_skills", []):
        story.append(Paragraph(f"- {escape(str(item))}", styles["BodyText"]))
    story.append(Paragraph("Project recommendations", styles["Heading2"]))
    for item in report.get("project_recommendations", []):
        story.append(Paragraph(f"- {escape(str(item))}", styles["BodyText"]))
    story.append(Paragraph("Question feedback", styles["Heading2"]))
    for item in report["question_feedback"]:
        story.append(Paragraph(
            f"<b>{escape(str(item['question_id']))}:</b> {escape(str(item['question']))}",
            styles["BodyText"],
        ))
        story.append(Paragraph(f"Score: {item['score']} / 5", styles["BodyText"]))
        story.append(Paragraph(escape(str(item["feedback"])), styles["BodyText"]))
        story.append(Spacer(1, 8))
    story.append(Paragraph(escape(str(report["feedback_disclaimer"])), styles["Italic"]))
    document.build(story)
    buffer.seek(0)
    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=interview-report-{interview_id}.pdf"},
    )
