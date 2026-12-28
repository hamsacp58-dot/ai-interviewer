from typing import Literal

from pydantic import BaseModel, Field, field_validator


class InterviewStart(BaseModel):
    mode: Literal["text", "video"] = "text"
    question_count: int = Field(default=8, ge=1, le=20)
    difficulty: str = "beginner_to_intermediate"


class AnswerSubmit(BaseModel):
    question_id: str = Field(min_length=1)
    answer: str = Field(min_length=1)

    @field_validator("answer")
    @classmethod
    def answer_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Answer cannot be empty.")
        return value
