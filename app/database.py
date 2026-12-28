import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import settings


def db_path() -> Path:
    if settings.database_url.startswith("sqlite:///"):
        value = settings.database_url.removeprefix("sqlite:///")
        return Path(value).resolve()
    return Path("ai_interviewer.db").resolve()


def connect() -> sqlite3.Connection:
    connection = sqlite3.connect(db_path(), check_same_thread=False)
    connection.row_factory = sqlite3.Row
    return connection


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def json_value(value) -> str:
    return json.dumps(value, ensure_ascii=False)


def json_rows(value) -> object:
    if value is None:
        return None
    return json.loads(value)


def init_db() -> None:
    db_path().parent.mkdir(parents=True, exist_ok=True)
    with connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS candidates (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                target_role TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS resumes (
                id TEXT PRIMARY KEY,
                candidate_id TEXT NOT NULL,
                original_filename TEXT NOT NULL,
                extracted_text TEXT,
                structured_summary TEXT,
                processing_status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(candidate_id) REFERENCES candidates(id)
            );
            CREATE TABLE IF NOT EXISTS interviews (
                id TEXT PRIMARY KEY,
                candidate_id TEXT NOT NULL,
                mode TEXT NOT NULL,
                status TEXT NOT NULL,
                question_count INTEGER NOT NULL,
                questions TEXT,
                conversation TEXT,
                answers TEXT,
                started_at TEXT,
                completed_at TEXT,
                ended_early INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY(candidate_id) REFERENCES candidates(id)
            );
            CREATE TABLE IF NOT EXISTS reports (
                id TEXT PRIMARY KEY,
                interview_id TEXT NOT NULL,
                overall_score REAL NOT NULL,
                category_scores TEXT NOT NULL,
                strengths TEXT NOT NULL,
                improvements TEXT NOT NULL,
                report_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(interview_id) REFERENCES interviews(id)
            );
            """
        )
