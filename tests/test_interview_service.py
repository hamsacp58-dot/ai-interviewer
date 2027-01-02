import pytest

from app.services.interview_service import validate_question_plan


def test_question_plan_normalizes_ids_and_limits_question_count():
    questions = validate_question_plan(
        {
            "questions": [
                {"text": "First question"},
                {"question_id": " Q2 ", "text": "Second question"},
            ]
        },
        1,
    )

    assert questions == [
        {
            "question_id": "Q1",
            "text": "First question",
            "category": "technical",
            "difficulty": "intermediate",
            "competency": "Role knowledge",
            "expected_points": [],
        }
    ]


@pytest.mark.parametrize(
    "plan",
    [
        {"questions": [{"question_id": "Q1", "text": "First"}, {"question_id": "Q1", "text": "Second"}]},
        {"questions": [{"question_id": "Q1", "text": None}]},
    ],
)
def test_question_plan_rejects_duplicate_ids_and_invalid_text(plan):
    with pytest.raises(ValueError):
        validate_question_plan(plan, 8)
