import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from app.core.config import settings

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:
    psycopg = None
    dict_row = None


def db_path() -> Path:
    if database_is_postgres():
        raise ValueError("PostgreSQL does not use db_path().")
    if settings.database_url.startswith("sqlite:///"):
        value = settings.database_url.removeprefix("sqlite:///")
        return Path(value).resolve()
    raise ValueError("DATABASE_URL must start with sqlite:/// or postgresql://.")


def database_is_postgres() -> bool:
    return settings.database_url.startswith(("postgresql://", "postgres://"))


class DatabaseConnection:
    def __init__(self, connection, postgres: bool):
        self._connection = connection
        self.postgres = postgres

    def execute(self, sql: str, params=()):
        if self.postgres:
            sql = sql.replace("?", "%s")
            return self._connection.execute(sql, params)
        return self._connection.execute(sql, params)

    def executescript(self, sql: str):
        if not hasattr(self._connection, "executescript"):
            raise RuntimeError("executescript is only supported by SQLite.")
        return self._connection.executescript(sql)

    def commit(self):
        self._connection.commit()

    def rollback(self):
        self._connection.rollback()

    def close(self):
        self._connection.close()


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    if database_is_postgres():
        if psycopg is None:
            raise RuntimeError("PostgreSQL support requires the psycopg dependency.")
        dsn = settings.database_url.replace("postgres://", "postgresql://", 1)
        connection = psycopg.connect(dsn, row_factory=dict_row)
        wrapped = DatabaseConnection(connection, postgres=True)
    else:
        connection = sqlite3.connect(db_path(), check_same_thread=False)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        wrapped = DatabaseConnection(connection, postgres=False)
    try:
        yield wrapped
        wrapped.commit()
    except BaseException:
        wrapped.rollback()
        raise
    finally:
        wrapped.close()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def json_value(value) -> str:
    return json.dumps(value, ensure_ascii=False)


def json_rows(value) -> object:
    if value is None:
        return None
    return json.loads(value)


def database_error_types():
    types = [sqlite3.Error]
    if psycopg is not None:
        types.append(psycopg.Error)
    return tuple(types)


def database_integrity_error_types():
    types = [sqlite3.IntegrityError]
    if psycopg is not None:
        types.append(psycopg.IntegrityError)
    return tuple(types)


def init_db() -> None:
    if database_is_postgres():
        with connect() as conn:
            statements = [
                """CREATE TABLE IF NOT EXISTS candidates (
                    id TEXT PRIMARY KEY, name TEXT NOT NULL, target_role TEXT NOT NULL,
                    owner_id TEXT, created_at TEXT NOT NULL)""",
                """CREATE TABLE IF NOT EXISTS resumes (
                    id TEXT PRIMARY KEY, candidate_id TEXT NOT NULL,
                    original_filename TEXT NOT NULL, extracted_text TEXT,
                    structured_summary TEXT, processing_status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(candidate_id) REFERENCES candidates(id))""",
                """CREATE TABLE IF NOT EXISTS interviews (
                    id TEXT PRIMARY KEY, candidate_id TEXT NOT NULL, mode TEXT NOT NULL,
                    status TEXT NOT NULL, question_count INTEGER NOT NULL,
                    questions TEXT, conversation TEXT, answers TEXT,
                    started_at TEXT, completed_at TEXT,
                    ended_early INTEGER NOT NULL DEFAULT 0,
                    FOREIGN KEY(candidate_id) REFERENCES candidates(id))""",
                """CREATE TABLE IF NOT EXISTS reports (
                    id TEXT PRIMARY KEY, interview_id TEXT NOT NULL,
                    overall_score REAL NOT NULL, category_scores TEXT NOT NULL,
                    strengths TEXT NOT NULL, improvements TEXT NOT NULL,
                    report_json TEXT NOT NULL, created_at TEXT NOT NULL,
                    FOREIGN KEY(interview_id) REFERENCES interviews(id))""",
                """CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL, email_verified_at TEXT,
                    created_at TEXT NOT NULL)""",
                """CREATE TABLE IF NOT EXISTS auth_sessions (
                    token TEXT PRIMARY KEY, user_id TEXT NOT NULL,
                    created_at TEXT NOT NULL, expires_at TEXT NOT NULL,
                    FOREIGN KEY(user_id) REFERENCES users(id))""",
                """CREATE TABLE IF NOT EXISTS account_tokens (
                    token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL,
                    purpose TEXT NOT NULL, created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    FOREIGN KEY(user_id) REFERENCES users(id))""",
                """CREATE TABLE IF NOT EXISTS rate_limits (
                    scope TEXT NOT NULL, subject_hash TEXT NOT NULL,
                    window_bucket INTEGER NOT NULL, request_count INTEGER NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (scope, subject_hash))""",
                "CREATE INDEX IF NOT EXISTS candidates_owner_idx ON candidates(owner_id)",
                "CREATE INDEX IF NOT EXISTS interviews_candidate_idx ON interviews(candidate_id)",
                "CREATE INDEX IF NOT EXISTS reports_interview_idx ON reports(interview_id)",
                "CREATE INDEX IF NOT EXISTS auth_sessions_user_idx ON auth_sessions(user_id)",
                "CREATE INDEX IF NOT EXISTS account_tokens_user_idx ON account_tokens(user_id)",
                "ALTER TABLE candidates ADD COLUMN IF NOT EXISTS owner_id TEXT",
                "ALTER TABLE users ADD COLUMN IF NOT EXISTS email_verified_at TEXT",
            ]
            for statement in statements:
                conn.execute(statement)
        return

    db_path().parent.mkdir(parents=True, exist_ok=True)
    with connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS candidates (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                target_role TEXT NOT NULL,
                owner_id TEXT,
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
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                email_verified_at TEXT,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS auth_sessions (
                token TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id)
            );
            CREATE TABLE IF NOT EXISTS account_tokens (
                token_hash TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                purpose TEXT NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id)
            );
            CREATE TABLE IF NOT EXISTS rate_limits (
                scope TEXT NOT NULL,
                subject_hash TEXT NOT NULL,
                window_bucket INTEGER NOT NULL,
                request_count INTEGER NOT NULL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (scope, subject_hash)
            );
            """
        )
        candidate_columns = {
            row["name"] for row in conn.execute("PRAGMA table_info(candidates)").fetchall()
        }
        if "owner_id" not in candidate_columns:
            conn.execute("ALTER TABLE candidates ADD COLUMN owner_id TEXT")
        user_columns = {
            row["name"] for row in conn.execute("PRAGMA table_info(users)").fetchall()
        }
        if "email_verified_at" not in user_columns:
            conn.execute("ALTER TABLE users ADD COLUMN email_verified_at TEXT")
            conn.execute("UPDATE users SET email_verified_at = created_at WHERE email_verified_at IS NULL")
