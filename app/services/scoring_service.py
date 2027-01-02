from typing import Any

WEIGHTS = {
    "technical_correctness": 0.35,
    "role_relevance": 0.20,
    "problem_solving": 0.20,
    "communication": 0.15,
    "examples": 0.10,
}

CATEGORY_LABELS = {
    "technical_correctness": "Technical correctness",
    "role_relevance": "Role relevance",
    "problem_solving": "Problem-solving approach",
    "communication": "Communication and structure",
    "examples": "Examples and evidence",
}


def validate_evaluation(evaluation: dict[str, Any], question_id: str) -> dict[str, Any]:
    score = evaluation.get("score")
    if not isinstance(score, int) or isinstance(score, bool):
        raise ValueError("Invalid per-answer score.")
    if not 0 <= score <= 5:
        raise ValueError("Per-answer score must be from 0 through 5.")

    category_scores = evaluation.get("category_scores")
    if not isinstance(category_scores, dict):
        raise ValueError("Invalid category scores.")
    normalized_categories = {}
    for key in WEIGHTS:
        value = category_scores.get(key)
        if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 5:
            raise ValueError(f"Invalid score for {key}.")
        normalized_categories[key] = value

    return {
        "question_id": question_id,
        "score": score,
        "category_scores": normalized_categories,
        "strengths": [str(item) for item in evaluation.get("strengths", []) if str(item).strip()]
        if isinstance(evaluation.get("strengths"), list)
        else [],
        "improvements": [str(item) for item in evaluation.get("improvements", []) if str(item).strip()]
        if isinstance(evaluation.get("improvements"), list)
        else [],
        "missing_skills": [str(item) for item in evaluation.get("missing_skills", []) if str(item).strip()]
        if isinstance(evaluation.get("missing_skills"), list)
        else [],
        "project_recommendations": [
            str(item)
            for item in evaluation.get("project_recommendations", [])
            if str(item).strip()
        ]
        if isinstance(evaluation.get("project_recommendations"), list)
        else [],
        "feedback": str(evaluation.get("feedback") or "").strip(),
    }


def calculate_report(
    candidate_name: str,
    target_role: str,
    mode: str,
    interview_date: str,
    ended_early: bool,
    questions: list[dict[str, Any]],
    evaluations: list[dict[str, Any]],
    answers: list[dict[str, Any]],
) -> dict[str, Any]:
    category_values = {key: [] for key in WEIGHTS}
    for evaluation in evaluations:
        for key, value in evaluation["category_scores"].items():
            category_values[key].append(value)

    category_scores = {}
    overall = 0.0
    assessed_weight = 0.0
    for key, weight in WEIGHTS.items():
        values = category_values[key]
        if not values:
            category_scores[key] = {"status": "not_assessed", "score": None}
            continue
        percentage = (sum(values) / len(values) / 5) * 100
        category_scores[key] = {
            "status": "assessed",
            "score": round(percentage, 1),
            "label": CATEGORY_LABELS[key],
        }
        overall += percentage * weight
        assessed_weight += weight

    if assessed_weight and assessed_weight < 1:
        overall = overall / assessed_weight
    overall = round(max(0, min(100, overall)), 1)

    strengths = []
    improvements = []
    missing_skills = []
    project_recommendations = []
    question_feedback = []
    answer_map = {item["question_id"]: item["answer"] for item in answers}
    for evaluation in evaluations:
        strengths.extend(evaluation["strengths"])
        improvements.extend(evaluation["improvements"])
        missing_skills.extend(evaluation.get("missing_skills", []))
        project_recommendations.extend(evaluation.get("project_recommendations", []))
        question = next(
            (item for item in questions if item["question_id"] == evaluation["question_id"]),
            {"text": "Question", "category": "General"},
        )
        question_feedback.append(
            {
                "question_id": evaluation["question_id"],
                "question": question["text"],
                "answer": answer_map.get(evaluation["question_id"], ""),
                "score": evaluation["score"],
                "feedback": evaluation["feedback"],
                "strengths": evaluation["strengths"],
                "improvements": evaluation["improvements"],
            }
        )

    def unique(items: list[str]) -> list[str]:
        seen = set()
        result = []
        for item in items:
            if item not in seen:
                seen.add(item)
                result.append(item)
        return result

    if not strengths:
        strengths = ["The interview was completed and your answers were assessed consistently."]
    if not improvements:
        improvements = ["Continue practising clear, structured examples tied to your projects."]

    return {
        "candidate_name": candidate_name,
        "target_role": target_role,
        "interview_date": interview_date,
        "interview_mode": mode,
        "answered_count": len(answers),
        "planned_question_count": len(questions),
        "ended_early": ended_early,
        "overall_score": overall,
        "category_scores": category_scores,
        "strengths": unique(strengths)[:8],
        "areas_to_improve": unique(improvements)[:8],
        "improvement_suggestions": unique(improvements)[:8],
        "missing_skills": unique(missing_skills)[:8],
        "project_recommendations": unique(project_recommendations)[:8],
        "question_feedback": question_feedback,
        "score_disclaimer": "This score is AI-generated practice feedback, not a scientifically validated measure of employability.",
        "feedback_disclaimer": "AI-generated feedback may contain errors. Verify technical details and use the report as a learning aid.",
    }
