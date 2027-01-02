import hashlib
import logging
import re
import secrets
import sqlite3
import time
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator

from app.core.config import settings
from app.core.security import generate_id, hash_password, verify_password
from app.database import connect, utc_now
from app.services.email_service import EmailDeliveryError, is_email_configured, send_email


router = APIRouter(prefix="/api/auth", tags=["authentication"])
SESSION_COOKIE = "ai_session"
DEMO_COOKIE = "ai_demo"
SESSION_TTL_DAYS = 7
DEMO_TTL_HOURS = 12
EMAIL_LOCAL_PATTERN = re.compile(r"^[A-Z0-9.!#$%&'*+/=?^_`{|}~-]+$", re.IGNORECASE)
EMAIL_DOMAIN_LABEL_PATTERN = re.compile(r"^[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?$", re.IGNORECASE)
logger = logging.getLogger(__name__)
SMTP_CONFIGURATION_INSTRUCTIONS = (
    "Configure SMTP_USERNAME, SMTP_PASSWORD, and SMTP_SENDER; for Gmail, use "
    "SMTP_HOST=smtp.gmail.com, SMTP_PORT=587, and SMTP_USE_TLS=true."
)


def _token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def normalize_email(value: str) -> str:
    email = value.strip().lower()
    local, separator, domain = email.rpartition("@")
    labels = domain.split(".")
    if (
        not separator
        or len(email) > 254
        or len(local) > 64
        or not EMAIL_LOCAL_PATTERN.fullmatch(local)
        or local.startswith(".")
        or local.endswith(".")
        or ".." in local
        or len(labels) < 2
        or any(not EMAIL_DOMAIN_LABEL_PATTERN.fullmatch(label) for label in labels)
        or len(labels[-1]) < 2
        or not labels[-1].isalpha()
    ):
        raise ValueError("Enter a valid email address.")
    return email


class AccountCreate(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("name")
    @classmethod
    def valid_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Enter your name.")
        return value

    @field_validator("email")
    @classmethod
    def normalized_email(cls, value: str) -> str:
        return normalize_email(value)


class LoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalized_email(cls, value: str) -> str:
        return normalize_email(value)


class EmailRequest(BaseModel):
    email: str = Field(min_length=5, max_length=254)

    @field_validator("email")
    @classmethod
    def normalized_email(cls, value: str) -> str:
        return normalize_email(value)


class TokenRequest(BaseModel):
    token: str = Field(min_length=32, max_length=256)


class PasswordResetConfirm(BaseModel):
    token: str = Field(min_length=32, max_length=256)
    password: str = Field(min_length=8, max_length=128)


def create_session(response: Response, user_id: str) -> None:
    token = secrets.token_urlsafe(32)
    created = datetime.now(timezone.utc)
    expires = created + timedelta(days=SESSION_TTL_DAYS)
    created_text = created.isoformat(timespec="seconds").replace("+00:00", "Z")
    expires_text = expires.isoformat(timespec="seconds").replace("+00:00", "Z")
    with connect() as conn:
        conn.execute("DELETE FROM auth_sessions WHERE expires_at <= ?", (created_text,))
        conn.execute(
            "INSERT INTO auth_sessions (token, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
            (_token_digest(token), user_id, created_text, expires_text),
        )
    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.auth_cookie_secure,
        max_age=SESSION_TTL_DAYS * 24 * 60 * 60,
    )


def create_demo_session(request: Request, response: Response) -> None:
    token = request.cookies.get(DEMO_COOKIE)
    now = datetime.now(timezone.utc)
    now_text = now.isoformat(timespec="seconds").replace("+00:00", "Z")
    with connect() as conn:
        valid_session = (
            conn.execute(
                "SELECT token FROM demo_sessions WHERE token = ? AND expires_at > ?",
                (_token_digest(token), now_text),
            ).fetchone()
            if token
            else None
        )
    if not valid_session:
        token = secrets.token_urlsafe(32)
        expires = now + timedelta(hours=DEMO_TTL_HOURS)
        expires_text = expires.isoformat(timespec="seconds").replace("+00:00", "Z")
        with connect() as conn:
            conn.execute("DELETE FROM demo_sessions WHERE expires_at <= ?", (now_text,))
            conn.execute(
                "INSERT INTO demo_sessions (token, created_at, expires_at) VALUES (?, ?, ?)",
                (_token_digest(token), now_text, expires_text),
            )
    response.set_cookie(
        key=DEMO_COOKIE,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.auth_cookie_secure,
        max_age=DEMO_TTL_HOURS * 60 * 60,
    )


def get_session_user(request: Request) -> dict | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    now = utc_now()
    with connect() as conn:
        row = conn.execute(
            """
            SELECT users.id, users.name, users.email
            FROM auth_sessions
            JOIN users ON users.id = auth_sessions.user_id
            WHERE auth_sessions.token = ? AND auth_sessions.expires_at > ?
            """,
            (_token_digest(token), now),
        ).fetchone()
    return dict(row) if row else None


def get_access_owner(request: Request) -> str:
    user = get_session_user(request)
    if user:
        return f"user:{user['id']}"
    token = request.cookies.get(DEMO_COOKIE)
    if token:
        with connect() as conn:
            demo = conn.execute(
                "SELECT token FROM demo_sessions WHERE token = ? AND expires_at > ?",
                (_token_digest(token), utc_now()),
            ).fetchone()
        if demo:
            return f"demo:{_token_digest(token)}"
    raise HTTPException(status_code=401, detail="Sign in or open Try Demo to continue.")


def require_interview_owner(interview_id: str, request: Request) -> str:
    owner_id = get_access_owner(request)
    with connect() as conn:
        row = conn.execute(
            """SELECT i.id FROM interviews i
               JOIN candidates c ON c.id = i.candidate_id
               WHERE i.id = ? AND c.owner_id = ?""",
            (interview_id, owner_id),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Interview session not found.")
    return owner_id


def enforce_rate_limit(scope: str, subject: str, limit: int, window_seconds: int) -> None:
    now = int(time.time())
    bucket = now // window_seconds
    subject_hash = _token_digest(f"{scope}:{subject}")
    updated_at = utc_now()
    stale_before = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(
        timespec="seconds"
    ).replace("+00:00", "Z")
    with connect() as conn:
        conn.execute(
            """INSERT INTO rate_limits (scope, subject_hash, window_bucket, request_count, updated_at)
               VALUES (?, ?, ?, 1, ?)
               ON CONFLICT(scope, subject_hash) DO UPDATE SET
                   request_count = CASE
                       WHEN rate_limits.window_bucket = excluded.window_bucket
                       THEN rate_limits.request_count + 1
                       ELSE 1
                   END,
                   window_bucket = excluded.window_bucket,
                   updated_at = excluded.updated_at""",
            (scope, subject_hash, bucket, updated_at),
        )
        conn.execute("DELETE FROM rate_limits WHERE updated_at < ?", (stale_before,))
        row = conn.execute(
            "SELECT request_count FROM rate_limits WHERE scope = ? AND subject_hash = ?",
            (scope, subject_hash),
        ).fetchone()
    if row["request_count"] > limit:
        retry_after = window_seconds - (now % window_seconds)
        raise HTTPException(
            status_code=429,
            detail="Too many requests. Please wait before trying again.",
            headers={"Retry-After": str(retry_after)},
        )


def _issue_account_token(user_id: str, purpose: str, ttl: timedelta) -> str:
    token = secrets.token_urlsafe(32)
    created = datetime.now(timezone.utc)
    created_text = created.isoformat(timespec="seconds").replace("+00:00", "Z")
    expires_text = (created + ttl).isoformat(timespec="seconds").replace("+00:00", "Z")
    with connect() as conn:
        conn.execute("DELETE FROM account_tokens WHERE expires_at <= ?", (created_text,))
        conn.execute(
            "DELETE FROM account_tokens WHERE user_id = ? AND purpose = ?",
            (user_id, purpose),
        )
        conn.execute(
            """INSERT INTO account_tokens (token_hash, user_id, purpose, created_at, expires_at)
               VALUES (?, ?, ?, ?, ?)""",
            (_token_digest(token), user_id, purpose, created_text, expires_text),
        )
    return token


def _auth_link(request: Request, path: str, token: str) -> str:
    base_url = settings.public_base_url.strip().rstrip("/") or str(request.base_url).rstrip("/")
    return f"{base_url}{path}#token={token}"


@router.post("/signup")
def signup(payload: AccountCreate, request: Request, response: Response):
    enforce_rate_limit("auth-signup", payload.email, 5, 3600)
    verification_required = settings.auth_email_verification_required
    if verification_required and not is_email_configured():
        raise HTTPException(
            status_code=503,
            detail=(
                "Email verification is not configured on this server. "
                f"{SMTP_CONFIGURATION_INSTRUCTIONS}"
            ),
        )
    with connect() as conn:
        existing = conn.execute("SELECT id FROM users WHERE email = ?", (payload.email,)).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail="An account already exists with this email.")
        user_id = generate_id()
        try:
            conn.execute(
                """INSERT INTO users
                   (id, name, email, password_hash, email_verified_at, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    user_id,
                    payload.name,
                    payload.email,
                    hash_password(payload.password),
                    None if verification_required else utc_now(),
                    utc_now(),
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise HTTPException(status_code=409, detail="An account already exists with this email.") from exc
    if verification_required:
        token = _issue_account_token(user_id, "verify_email", timedelta(hours=24))
        try:
            send_email(
                payload.email,
                "Verify your AI Interviewer account",
                f"Verify your email address using this link:\n\n{_auth_link(request, '/verify-email', token)}\n\n"
                "This link expires in 24 hours. If you did not create this account, ignore this email.",
            )
        except EmailDeliveryError as exc:
            logger.warning("Signup verification email delivery failed (category=%s).", exc.category)
            with connect() as conn:
                conn.execute("DELETE FROM account_tokens WHERE user_id = ?", (user_id,))
                conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        return {"status": "verification_required", "email": payload.email}
    create_session(response, user_id)
    return {"status": "ok", "name": payload.name, "email": payload.email}


@router.post("/login")
def login(payload: LoginRequest, response: Response):
    enforce_rate_limit("auth-login", payload.email, 10, 900)
    with connect() as conn:
        user = conn.execute(
            "SELECT id, name, email, password_hash, email_verified_at FROM users WHERE email = ?",
            (payload.email,),
        ).fetchone()
    if not user or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Incorrect email or password.")
    if settings.auth_email_verification_required and not user["email_verified_at"]:
        raise HTTPException(
            status_code=401,
            detail="Incorrect email or password. If this account requires email verification, verify your address.",
        )
    create_session(response, user["id"])
    return {"status": "ok", "name": user["name"], "email": user["email"]}


@router.post("/verify")
def verify_email(payload: TokenRequest):
    token_hash = _token_digest(payload.token)
    now = utc_now()
    with connect() as conn:
        row = conn.execute(
            """SELECT user_id FROM account_tokens
               WHERE token_hash = ? AND purpose = 'verify_email' AND expires_at > ?""",
            (token_hash, now),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=400, detail="This verification link is invalid or expired.")
        conn.execute("UPDATE users SET email_verified_at = ? WHERE id = ?", (now, row["user_id"]))
        conn.execute("DELETE FROM account_tokens WHERE token_hash = ?", (token_hash,))
    return {"status": "verified"}


@router.post("/verification/resend")
def resend_verification(payload: EmailRequest, request: Request):
    enforce_rate_limit("verification-resend", payload.email, 3, 900)
    if not is_email_configured():
        raise HTTPException(
            status_code=503,
            detail=f"Email delivery is not configured on this server. {SMTP_CONFIGURATION_INSTRUCTIONS}",
        )
    with connect() as conn:
        user = conn.execute(
            "SELECT id, email_verified_at FROM users WHERE email = ?",
            (payload.email,),
        ).fetchone()
    if user and not user["email_verified_at"]:
        token = _issue_account_token(user["id"], "verify_email", timedelta(hours=24))
        try:
            send_email(
                payload.email,
                "Verify your AI Interviewer account",
                f"Verify your email address using this link:\n\n{_auth_link(request, '/verify-email', token)}\n\n"
                "This link expires in 24 hours. If you did not request this, ignore this email.",
            )
        except EmailDeliveryError as exc:
            logger.warning("Verification email delivery failed (category=%s).", exc.category)
            with connect() as conn:
                conn.execute(
                    "DELETE FROM account_tokens WHERE token_hash = ?",
                    (_token_digest(token),),
                )
    return {"status": "sent_if_account_exists"}


@router.post("/password-reset")
def request_password_reset(payload: EmailRequest, request: Request):
    enforce_rate_limit("password-reset", payload.email, 3, 900)
    if not is_email_configured():
        raise HTTPException(
            status_code=503,
            detail=f"Email delivery is not configured on this server. {SMTP_CONFIGURATION_INSTRUCTIONS}",
        )
    with connect() as conn:
        user = conn.execute(
            "SELECT id, email_verified_at FROM users WHERE email = ?",
            (payload.email,),
        ).fetchone()
    if user and (user["email_verified_at"] or not settings.auth_email_verification_required):
        token = _issue_account_token(user["id"], "password_reset", timedelta(hours=1))
        try:
            send_email(
                payload.email,
                "Reset your AI Interviewer password",
                f"Set a new password using this link:\n\n{_auth_link(request, '/reset-password', token)}\n\n"
                "This link expires in one hour. If you did not request this, ignore this email.",
            )
        except EmailDeliveryError as exc:
            logger.warning("Password reset email delivery failed (category=%s).", exc.category)
            with connect() as conn:
                conn.execute(
                    "DELETE FROM account_tokens WHERE token_hash = ?",
                    (_token_digest(token),),
                )
    return {"status": "sent_if_account_exists"}


@router.post("/password-reset/confirm")
def confirm_password_reset(payload: PasswordResetConfirm):
    token_hash = _token_digest(payload.token)
    now = utc_now()
    with connect() as conn:
        token = conn.execute(
            """SELECT user_id FROM account_tokens
               WHERE token_hash = ? AND purpose = 'password_reset' AND expires_at > ?""",
            (token_hash, now),
        ).fetchone()
        if not token:
            raise HTTPException(status_code=400, detail="This password reset link is invalid or expired.")
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (hash_password(payload.password), token["user_id"]),
        )
        conn.execute("DELETE FROM auth_sessions WHERE user_id = ?", (token["user_id"],))
        conn.execute("DELETE FROM account_tokens WHERE user_id = ?", (token["user_id"],))
    return {"status": "password_updated"}


@router.get("/me")
def me(request: Request):
    user = get_session_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not signed in.")
    return user


@router.post("/logout")
def logout(request: Request, response: Response):
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        with connect() as conn:
            conn.execute("DELETE FROM auth_sessions WHERE token = ?", (_token_digest(token),))
    response.delete_cookie(SESSION_COOKIE, secure=settings.auth_cookie_secure, httponly=True, samesite="lax")
    return {"status": "ok"}
