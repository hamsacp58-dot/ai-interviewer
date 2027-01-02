import pytest

from app.services.scoring_service import calculate_report, validate_evaluation


def test_validate_evaluation_range():
    evaluation = validate_evaluation(
        {
            "score": 4,
            "category_scores": {
                "technical_correctness": 4,
                "role_relevance": 5,
                "problem_solving": 3,
                "communication": 4,
                "examples": 3,
            },
            "strengths": ["Clear explanation"],
            "improvements": ["Add an example"],
            "missing_skills": ["Testing"],
            "project_recommendations": ["Build a small API project"],
            "feedback": "Good answer.",
        },
        "Q1",
    )
    assert evaluation["score"] == 4
    assert evaluation["question_id"] == "Q1"
    assert evaluation["missing_skills"] == ["Testing"]
    assert evaluation["project_recommendations"] == ["Build a small API project"]


def test_missing_categories_are_renormalized():
    report = calculate_report(
        candidate_name="Asha",
        target_role="Python Developer",
        mode="text",
        interview_date="2026-12-28",
        ended_early=True,
        questions=[
            {"question_id": "Q1", "text": "What is Python?", "category": "technical"}
        ],
        evaluations=[
            {
                "question_id": "Q1",
                "score": 3,
                "category_scores": {
                    "technical_correctness": 3,
                    "role_relevance": 3,
                    "problem_solving": 3,
                    "communication": 3,
                    "examples": 3,
                },
                "strengths": [],
                "improvements": [],
                "feedback": "A generally correct answer.",
            }
        ],
        answers=[{"question_id": "Q1", "answer": "It is a programming language."}],
    )
    assert 0 <= report["overall_score"] <= 100
    assert report["ended_early"] is True
    assert len(report["question_feedback"]) == 1


@pytest.mark.parametrize("score", [True, 4.5, "4"])
def test_validate_evaluation_rejects_non_integer_scores(score):
    with pytest.raises(ValueError, match="per-answer score"):
        validate_evaluation({"score": score}, "Q1")

