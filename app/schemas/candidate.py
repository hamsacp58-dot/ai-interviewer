from pydantic import BaseModel, Field, field_validator


class CandidateCreate(BaseModel):
    name: str = Field(min_length=1)
    target_role: str = Field(min_length=1)

    @field_validator("name", "target_role")
    @classmethod
    def no_whitespace(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field cannot be empty.")
        return value
