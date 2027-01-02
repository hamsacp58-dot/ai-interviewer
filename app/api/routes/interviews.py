from fastapi import APIRouter, HTTPException, Request

from app.api.routes.auth import enforce_rate_limit, get_access_owner, require_interview_owner
from app.database import connect, json_rows, json_value, utc_now
from app.core.security import generate_id
from app.schemas.interview import AnswerSubmit, InterviewStart
from app.services.groq_service import GroqService, GroqServiceError
from app.services.interview_service import create_question_plan
from app.services.scoring_service import calculate_report, validate_evaluation
from app.services.video_service import video_status

router = APIRouter(prefix="/api/interviews", tags=["interviews"])


@router.get("/history")
def interview_history(request: Request):
    owner_id = get_access_owner(request)
    with connect() as conn:
        rows = conn.execute(
            """SELECT i.id AS interview_id, c.name AS candidate_name, c.target_role,
                      r.overall_score, r.created_at
               FROM interviews i
               JOIN candidates c ON c.id = i.candidate_id
               JOIN reports r ON r.interview_id = i.id
               WHERE c.owner_id = ? AND i.status = 'completed' AND i.mode = 'text'
               ORDER BY r.created_at DESC
               LIMIT 50""",
            (owner_id,),
        ).fetchall()
    return {"interviews": [dict(row) for row in rows]}


@router.post("/{interview_id}/start")
def start_interview(interview_id: str, payload: InterviewStart, request: Request):
    owner_id = require_interview_owner(interview_id, request)
    enforce_rate_limit("interview-start", owner_id, 10, 3600)
    with connect() as conn:
        interview = conn.execute(
            """SELECT i.*, c.name, c.target_role
               FROM interviews i JOIN candidates c ON c.id = i.candidate_id
               WHERE i.id = ?""",
            (interview_id,),
        ).fetchone()
        resume = conn.execute(
            """SELECT structured_summary FROM resumes r
               JOIN interviews i ON i.candidate_id = r.candidate_id
               WHERE i.id = ? ORDER BY r.created_at DESC LIMIT 1""",
            (interview_id,),
        ).fetchone()
    if not interview:
        raise HTTPException(status_code=404, detail="Interview session not found.")
    if not resume:
        raise HTTPException(status_code=400, detail="Upload and process a resume before starting.")
    count = min(payload.question_count, 20)
    summary = json_rows(resume["structured_summary"]) or {}
    video_url = None
    if payload.mode == "video":
        status = video_status()
        if not status["configured"]:
            raise HTTPException(status_code=409, detail=status["message"])
        video_url = status["url"]
        questions = []
    else:
        try:
            questions = create_question_plan(
                interview["name"],
                interview["target_role"],
                summary,
                payload.difficulty,
                count,
            )
        except GroqServiceError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except (ValueError, KeyError) as exc:
            raise HTTPException(status_code=502, detail="The interview plan could not be validated.") from exc

    with connect() as conn:
        conn.execute(
            """UPDATE interviews
               SET mode=?, status='in_progress', question_count=?, questions=?, conversation='[]',
                   answers='[]', started_at=?, completed_at=NULL, ended_early=0
               WHERE id=?""",
            (payload.mode, len(questions), json_value(questions), utc_now(), interview_id),
        )
    return {
        "status": "started",
        "mode": payload.mode,
        "question": questions[0] if questions else None,
        "video_url": video_url,
        "progress": {"answered": 0, "total": len(questions)},
    }


@router.get("/{interview_id}/question")
def current_question(interview_id: str, request: Request):
    require_interview_owner(interview_id, request)
    with connect() as conn:
        interview = conn.execute("SELECT * FROM interviews WHERE id = ?", (interview_id,)).fetchone()
    if not interview:
        raise HTTPException(status_code=404, detail="Interview session not found.")
    if interview["mode"] == "video":
        raise HTTPException(status_code=409, detail="Questions for video mode are managed by Beyond Presence.")
    if interview["status"] == "completed":
        raise HTTPException(status_code=409, detail="This interview is already completed.")
    questions = json_rows(interview["questions"]) or []
    answers = json_rows(interview["answers"]) or []
    answered_ids = {item["question_id"] for item in answers}
    for question in questions:
        if question["question_id"] not in answered_ids:
            return {
                "question": question,
                "progress": {"answered": len(answered_ids), "total": len(questions)},
            }
    return {
        "question": None,
        "progress": {"answered": len(answered_ids), "total": len(questions)},
    }


@router.post("/{interview_id}/answer")
def submit_answer(interview_id: str, payload: AnswerSubmit, request: Request):
    owner_id = require_interview_owner(interview_id, request)
    enforce_rate_limit("answer-submit", owner_id, 50, 3600)
    with connect() as conn:
        interview = conn.execute(
            """SELECT i.*, c.target_role
               FROM interviews i JOIN candidates c ON c.id = i.candidate_id
               WHERE i.id=?""",
            (interview_id,),
        ).fetchone()
    if not interview:
        raise HTTPException(status_code=404, detail="Interview session not found.")
    if interview["mode"] == "video":
        raise HTTPException(status_code=409, detail="Answers for video mode are managed by Beyond Presence.")
    if interview["status"] == "completed":
        raise HTTPException(status_code=409, detail="This interview is already completed.")

    questions = json_rows(interview["questions"]) or []
    answers = json_rows(interview["answers"]) or []
    question = next(
        (item for item in questions if item["question_id"] == payload.question_id),
        None,
    )
    if not question:
        raise HTTPException(status_code=400, detail="Unknown question ID.")
    existing_answer = next(
        (item for item in answers if item["question_id"] == payload.question_id),
        None,
    )
    if existing_answer and existing_answer.get("evaluation") is not None:
        raise HTTPException(status_code=409, detail="This answer has already been submitted.")

    answer_record = existing_answer or {
        "question_id": payload.question_id,
        "answer": payload.answer,
        "evaluation": None,
    }
    if existing_answer:
        answer_record["answer"] = payload.answer
    else:
        answers.append(answer_record)

    conversation = json_rows(interview["conversation"]) or []
    if not existing_answer:
        conversation.append({"role": "interviewer", "text": question["text"]})
        conversation.append({"role": "candidate", "text": payload.answer})
    else:
        conversation.append({"role": "candidate", "text": payload.answer})

    with connect() as conn:
        conn.execute(
            "UPDATE interviews SET answers=?, conversation=? WHERE id=?",
            (json_value(answers), json_value(conversation), interview_id),
        )

    try:
        evaluation = GroqService().evaluate_answer(question, payload.answer, interview["target_role"])
        evaluation = validate_evaluation(evaluation, payload.question_id)
    except GroqServiceError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"{exc} Your submitted answer was preserved; retry evaluation.",
        ) from exc
    except (ValueError, KeyError) as exc:
        raise HTTPException(
            status_code=502,
            detail="The answer evaluation was invalid. Your submitted answer was preserved; retry evaluation.",
        ) from exc
    answer_record["evaluation"] = evaluation

    with connect() as conn:
        conn.execute(
            "UPDATE interviews SET answers=?, conversation=? WHERE id=?",
            (json_value(answers), json_value(conversation), interview_id),
        )

    answered_ids = {item["question_id"] for item in answers}
    next_question = next(
        (item for item in questions if item["question_id"] not in answered_ids),
        None,
    )
    return {
        "status": "accepted",
        "next_question": next_question,
        "progress": {"answered": len(answered_ids), "total": len(questions)},
    }


@router.post("/{interview_id}/finish")
def finish_interview(interview_id: str, request: Request, ended_early: bool = False):
    require_interview_owner(interview_id, request)
    with connect() as conn:
        interview = conn.execute(
            """SELECT i.*, c.name, c.target_role
               FROM interviews i JOIN candidates c ON c.id=i.candidate_id
               WHERE i.id=?""",
            (interview_id,),
        ).fetchone()
    if not interview:
        raise HTTPException(status_code=404, detail="Interview session not found.")
    if interview["mode"] == "video":
        if interview["status"] != "completed":
            with connect() as conn:
                conn.execute(
                    "UPDATE interviews SET status='completed', completed_at=?, ended_early=? WHERE id=?",
                    (utc_now(), 1 if ended_early else 0, interview_id),
                )
        return {"status": "completed", "report": None}
    if interview["status"] == "completed":
        report = conn.execute(
            "SELECT report_json FROM reports WHERE interview_id=? ORDER BY created_at DESC LIMIT 1",
            (interview_id,),
        ).fetchone()
        if report:
            return {"status": "completed", "report": json_rows(report["report_json"])}

    questions = json_rows(interview["questions"]) or []
    answers = json_rows(interview["answers"]) or []
    evaluations = [
        item["evaluation"]
        for item in answers
        if item.get("evaluation") is not None
    ]
    report = calculate_report(
        candidate_name=interview["name"],
        target_role=interview["target_role"],
        mode=interview["mode"],
        interview_date=utc_now(),
        ended_early=bool(ended_early),
        questions=questions,
        evaluations=evaluations,
        answers=answers,
    )

    report_id = generate_id()
    with connect() as conn:
        conn.execute(
            """INSERT INTO reports
               (id, interview_id, overall_score, category_scores, strengths, improvements,
                report_json, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                report_id,
                interview_id,
                report["overall_score"],
                json_value(report["category_scores"]),
                json_value(report["strengths"]),
                json_value(report["areas_to_improve"]),
                json_value(report),
                utc_now(),
            ),
        )
        conn.execute(
            "UPDATE interviews SET status='completed', completed_at=?, ended_early=? WHERE id=?",
            (utc_now(), 1 if ended_early else 0, interview_id),
        )
    return {"status": "completed", "report": report}
