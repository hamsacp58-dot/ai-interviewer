from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, SecretStr


class Settings(BaseSettings):
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-20b"
    beyond_presence_agent_id: str = ""
    database_url: str = "sqlite:///./ai_interviewer.db"
    max_resume_size_mb: int = 5
    max_interview_questions: int = 8
    cors_origins: str = "http://localhost:8000,http://127.0.0.1:8000"
    auth_cookie_secure: bool = False
    auth_email_verification_required: bool = False
    public_base_url: str = "http://127.0.0.1:8000"
    email_provider: str = "smtp"
    brevo_api_key: SecretStr = SecretStr("")
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_sender: str = ""
    smtp_use_tls: bool = True
    smtp_timeout_seconds: int = Field(default=10, ge=1, le=60)

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()

