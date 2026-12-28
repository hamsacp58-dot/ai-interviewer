from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-20b"
    beyond_presence_api_key: str = ""
    beyond_presence_avatar_id: str = ""
    beyond_presence_agent_id: str = ""
    database_url: str = "sqlite:///./ai_interviewer.db"
    max_resume_size_mb: int = 5
    max_interview_questions: int = 8
    cors_origins: str = "http://localhost:8000,http://127.0.0.1:8000"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()

