from typing import Any

from app.services.groq_service import GroqService


def validate_question_plan(plan: dict[str, Any], count: int) -> list[dict[str, Any]]:
    raw_questions = plan.get("questions")
    if not isinstance(raw_questions, list) or not raw_questions:
        raise ValueError("The question plan was empty.")

    validated = []
    question_ids = set()
    for index, item in enumerate(raw_questions[:count], start=1):
        if not isinstance(item, dict):
            raise ValueError("The question plan contains an invalid question.")
        text = item.get("text")
        if not isinstance(text, str) or not text.strip():
            raise ValueError("The question plan contains an invalid question.")
        question_id = item.get("question_id")
        if not isinstance(question_id, str) or not question_id.strip():
            question_id = f"Q{index}"
        else:
            question_id = question_id.strip()
        if question_id in question_ids:
            raise ValueError("The question plan contains duplicate question IDs.")
        question_ids.add(question_id)
        validated.append(
            {
                "question_id": question_id,
                "text": text.strip(),
                "category": str(item.get("category") or "technical"),
                "difficulty": str(item.get("difficulty") or "intermediate"),
                "competency": str(item.get("competency") or "Role knowledge"),
                "expected_points": item.get("expected_points")
                if isinstance(item.get("expected_points"), list)
                else [],
            }
        )
    return validated


def create_question_plan(
    candidate_name: str,
    target_role: str,
    resume_summary: dict[str, Any],
    difficulty: str,
    question_count: int,
) -> list[dict[str, Any]]:
    plan = GroqService().generate_questions(
        candidate_name, target_role, resume_summary, difficulty, question_count
    )
    return validate_question_plan(plan, question_count)
