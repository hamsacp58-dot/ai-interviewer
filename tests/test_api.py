import io
import json
import sqlite3
import re
import smtplib
import ssl
from uuid import uuid4
from urllib.error import HTTPError

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.main import app
from app.database import connect, db_path, init_db, json_value, utc_now
from app.core.security import generate_id
from app.core.config import Settings, settings
from app.api.routes.auth import enforce_rate_limit
from app.services import email_service

client = TestClient(app)


@pytest.fixture(autouse=True)
def signed_in_account(monkeypatch):
    monkeypatch.setattr(settings, "auth_email_verification_required", False)
    response = client.post(
        "/api/auth/signup",
        json={
            "name": "API Test User",
            "email": f"api-test-{uuid4().hex}@example.test",
            "password": "Practice-Password-123",
        },
    )
    assert response.status_code == 200
    yield
    client.cookies.clear()


def test_landing_page_actions_open_their_pages():
    landing = client.get("/")
    assert landing.status_code == 200
    assert 'href="/signup">Create Your Account</a>' in landing.text
    assert 'href="/login">Log in</a>' in landing.text
    assert "/demo" not in landing.text
    assert "Try Demo" not in landing.text

    assert client.get("/signup").status_code == 200
    assert client.get("/login").status_code == 200
    assert client.get("/forgot-password").status_code == 200
    assert client.get("/reset-password").status_code == 200
    assert client.get("/verify-email").status_code == 200
    assert client.get("/demo").status_code == 404
    assert "Try Demo" not in client.get("/signup").text
    assert "Try Demo" not in client.get("/login").text


def test_interview_api_requires_account_access_and_isolates_users():
    anonymous = TestClient(app, follow_redirects=False)
    assert anonymous.get("/dashboard").status_code == 303
    assert anonymous.post(
        "/api/candidates",
        json={"name": "Anonymous", "target_role": "Developer"},
    ).status_code == 401
    assert anonymous.get("/api/interviews/history").status_code == 401
    anonymous.cookies.set("ai_demo", "legacy-demo-token")
    assert anonymous.post(
        "/api/candidates",
        json={"name": "Former Demo", "target_role": "Developer"},
    ).status_code == 401

    created = client.post(
        "/api/candidates",
        json={"name": "Account Candidate", "target_role": "Developer"},
    )
    assert created.status_code == 200
    interview_id = created.json()["interview_id"]
    assert client.get(f"/api/interviews/{interview_id}/question").status_code == 200

    other = TestClient(app)
    assert other.post(
        "/api/auth/signup",
        json={
            "name": "Other User",
            "email": f"other-{uuid4().hex}@example.test",
            "password": "Practice-Password-123",
        },
    ).status_code == 200
    protected_paths = [
        ("GET", f"/api/interviews/{interview_id}/question", None),
        ("GET", f"/api/interviews/{interview_id}/resume-summary", None),
        ("POST", f"/api/interviews/{interview_id}/start", {"json": {"mode": "text"}}),
        ("POST", f"/api/interviews/{interview_id}/answer", {"json": {"question_id": "Q1", "answer": "test"}}),
        ("POST", f"/api/interviews/{interview_id}/finish", None),
        ("GET", f"/api/interviews/{interview_id}/report", None),
        ("GET", f"/api/interviews/{interview_id}/report/pdf", None),
    ]
    for method, path, options in protected_paths:
        response = other.request(method, path, **(options or {}))
        assert response.status_code == 404
    assert other.get("/api/interviews/history").json() == {"interviews": []}
    assert other.post(
        f"/api/interviews/{interview_id}/resume",
        files={"file": ("resume.pdf", b"%PDF-1.4", "application/pdf")},
    ).status_code == 404
    assert other.delete(f"/api/interviews/{interview_id}").status_code == 404
    assert client.delete(f"/api/interviews/{interview_id}").status_code == 200


def test_signup_and_login_require_matching_credentials():
    account = TestClient(app)
    email = f"audit-{uuid4().hex}@example.test"
    credentials = {"name": "Audit User", "email": email, "password": "Practice-Password-123"}
    created = account.post("/api/auth/signup", json=credentials)
    assert created.status_code == 200
    assert "password" not in created.json()
    assert account.get("/api/auth/me").status_code == 200
    assert account.get("/dashboard").status_code == 200
    assert account.get("/demo", follow_redirects=False).status_code == 404

    assert account.post("/api/auth/signup", json=credentials).status_code == 409
    account.post("/api/auth/logout")
    assert account.get("/dashboard", follow_redirects=False).status_code == 303
    malformed = account.post(
        "/api/auth/signup",
        json={"name": "Bad Email", "email": "not-an-email", "password": "Practice-Password-123"},
    )
    assert malformed.status_code == 422

    rejected = account.post(
        "/api/auth/login",
        json={"email": email, "password": "incorrect-password"},
    )
    assert rejected.status_code == 401
    accepted = account.post(
        "/api/auth/login",
        json={"email": email.upper(), "password": credentials["password"]},
    )
    assert accepted.status_code == 200
    assert account.get("/dashboard").status_code == 200
    identity = account.get("/api/auth/me").json()
    assert identity["email"] == email
    token = account.cookies.get("ai_session")
    with connect() as conn:
        stored_token = conn.execute(
            "SELECT token FROM auth_sessions WHERE user_id = ?",
            (identity["id"],),
        ).fetchone()["token"]
    assert stored_token != token


def test_signup_rejects_weak_password():
    account = TestClient(app)
    response = account.post(
        "/api/auth/signup",
        json={
            "name": "Weak Password",
            "email": f"weak-{uuid4().hex}@example.test",
            "password": "alllowercase123",
        },
    )
    assert response.status_code == 422


def test_auth_cookies_use_secure_flag_when_enabled(monkeypatch):
    monkeypatch.setattr(settings, "auth_cookie_secure", True)
    account = TestClient(app)
    response = account.post(
        "/api/auth/signup",
        json={
            "name": "Secure Cookie",
            "email": f"secure-{uuid4().hex}@example.test",
            "password": "Practice-Password-123",
        },
    )
    assert response.status_code == 200
    cookie_header = response.headers["set-cookie"].lower()
    assert "httponly" in cookie_header
    assert "samesite=lax" in cookie_header
    assert "secure" in cookie_header


def test_email_verification_and_single_use_password_reset(monkeypatch):
    sent_messages = []
    monkeypatch.setattr(settings, "auth_email_verification_required", True)
    monkeypatch.setattr(settings, "smtp_host", "smtp.gmail.com")
    monkeypatch.setattr(settings, "smtp_username", "interviewer@example.test")
    monkeypatch.setattr(settings, "smtp_password", SecretStr("mock-test-app-password"))
    monkeypatch.setattr(settings, "smtp_sender", "interviewer@example.test")
    monkeypatch.setattr(settings, "smtp_use_tls", True)
    monkeypatch.setattr(
        "app.api.routes.auth.send_email",
        lambda recipient, subject, body: sent_messages.append((recipient, subject, body)),
    )
    account = TestClient(app)
    email = f"verified-{uuid4().hex}@example.test"
    password = "Practice-Password-123"

    created = account.post(
        "/api/auth/signup",
        json={"name": "Verified User", "email": email, "password": password},
    )
    assert created.status_code == 200
    assert created.json()["status"] == "verification_required"
    assert sent_messages[-1][0] == email
    assert sent_messages[-1][1] == "Verify your AI Interviewer account"
    assert "/verify-email#token=" in sent_messages[-1][2]
    assert "expires in 24 hours" in sent_messages[-1][2]
    assert account.get("/api/auth/me").status_code == 401
    assert account.post("/api/auth/login", json={"email": email, "password": password}).status_code == 401
    original_verify_token = re.search(r"token=([A-Za-z0-9_-]+)", sent_messages[-1][2]).group(1)
    assert account.post("/api/auth/verification/resend", json={"email": email}).status_code == 200
    verify_token = re.search(r"token=([A-Za-z0-9_-]+)", sent_messages[-1][2]).group(1)
    assert account.post("/api/auth/verify", json={"token": original_verify_token}).status_code == 400
    with connect() as conn:
        conn.execute(
            "UPDATE account_tokens SET expires_at = '2000-01-01T00:00:00Z' "
            "WHERE user_id = (SELECT id FROM users WHERE email = ?) AND purpose = 'verify_email'",
            (email,),
        )
    assert account.post("/api/auth/verify", json={"token": verify_token}).status_code == 400
    assert account.post("/api/auth/verification/resend", json={"email": email}).status_code == 200
    verify_token = re.search(r"token=([A-Za-z0-9_-]+)", sent_messages[-1][2]).group(1)

    verified = account.post("/api/auth/verify", json={"token": verify_token})
    assert verified.status_code == 200
    assert account.post("/api/auth/verify", json={"token": verify_token}).status_code == 400
    assert account.post("/api/auth/login", json={"email": email, "password": password}).status_code == 200

    requested = account.post("/api/auth/password-reset", json={"email": email})
    assert requested.status_code == 200
    assert sent_messages[-1][0] == email
    assert sent_messages[-1][1] == "Reset your AI Interviewer password"
    assert "/reset-password#token=" in sent_messages[-1][2]
    assert "expires in one hour" in sent_messages[-1][2]
    reset_token = re.search(r"token=([A-Za-z0-9_-]+)", sent_messages[-1][2]).group(1)
    with connect() as conn:
        conn.execute(
            "UPDATE account_tokens SET expires_at = '2000-01-01T00:00:00Z' "
            "WHERE user_id = (SELECT id FROM users WHERE email = ?) AND purpose = 'password_reset'",
            (email,),
        )
    expired = account.post(
        "/api/auth/password-reset/confirm",
        json={"token": reset_token, "password": "New-Practice-Password-456"},
    )
    assert expired.status_code == 400
    assert account.post("/api/auth/password-reset", json={"email": email}).status_code == 200
    reset_token = re.search(r"token=([A-Za-z0-9_-]+)", sent_messages[-1][2]).group(1)
    changed = account.post(
        "/api/auth/password-reset/confirm",
        json={"token": reset_token, "password": "New-Practice-Password-456"},
    )
    assert changed.status_code == 200
    assert account.get("/api/auth/me").status_code == 401
    assert account.post(
        "/api/auth/password-reset/confirm",
        json={"token": reset_token, "password": "Another-Password-789"},
    ).status_code == 400
    assert account.post("/api/auth/login", json={"email": email, "password": password}).status_code == 401
    assert account.post(
        "/api/auth/login",
        json={"email": email, "password": "New-Practice-Password-456"},
    ).status_code == 200
    missing_account_reset = account.post(
        "/api/auth/password-reset",
        json={"email": f"missing-{uuid4().hex}@example.test"},
    )
    assert missing_account_reset.status_code == 200


def test_smtp_environment_variables_load_securely(monkeypatch):
    values = {
        "SMTP_USERNAME": "smtp-user@example.test",
        "SMTP_PASSWORD": "mock-test-app-password",
        "SMTP_SENDER": "smtp-sender@example.test",
        "SMTP_HOST": "smtp.gmail.com",
        "SMTP_PORT": "587",
        "SMTP_USE_TLS": "true",
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)

    configured = Settings(_env_file=None)

    assert configured.smtp_username == values["SMTP_USERNAME"]
    assert configured.smtp_password == SecretStr(values["SMTP_PASSWORD"])
    assert values["SMTP_PASSWORD"] not in repr(configured.smtp_password)
    assert configured.smtp_sender == values["SMTP_SENDER"]
    assert configured.smtp_host == "smtp.gmail.com"
    assert configured.smtp_port == 587
    assert configured.smtp_use_tls is True


def test_brevo_api_email_uses_secret_and_verified_sender(monkeypatch):
    from app.services import email_service

    requests = []

    class FakeResponse:
        status = 201

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

    monkeypatch.setattr(settings, "email_provider", "brevo")
    monkeypatch.setattr(settings, "brevo_api_key", SecretStr("test-brevo-secret"))
    monkeypatch.setattr(settings, "smtp_sender", "verified@example.test")
    monkeypatch.setattr(
        email_service,
        "urlopen",
        lambda request, timeout: (requests.append((request, timeout)) or FakeResponse()),
    )

    assert email_service.is_email_configured()
    email_service.send_email("user@example.test", "Verify account", "Open this link.")

    request, timeout = requests[0]
    assert request.full_url == "https://api.brevo.com/v3/smtp/email"
    assert request.get_header("Api-key") == "test-brevo-secret"
    assert json.loads(request.data) == {
        "sender": {"email": "verified@example.test"},
        "to": [{"email": "user@example.test"}],
        "subject": "Verify account",
        "textContent": "Open this link.",
    }
    assert timeout == settings.smtp_timeout_seconds


def test_brevo_api_email_reports_authentication_failure_without_response_body(monkeypatch):
    from app.services import email_service

    monkeypatch.setattr(settings, "email_provider", "brevo")
    monkeypatch.setattr(settings, "brevo_api_key", SecretStr("private-test-key"))
    monkeypatch.setattr(settings, "smtp_sender", "verified@example.test")
    monkeypatch.setattr(
        email_service,
        "urlopen",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            HTTPError(
                email_service.BREVO_EMAIL_URL,
                401,
                "Unauthorized",
                {},
                io.BytesIO(b"private provider response"),
            )
        ),
    )

    with pytest.raises(email_service.EmailDeliveryError) as error:
        email_service.send_email("user@example.test", "Verify account", "Open this link.")

    assert error.value.category == "authentication"
    assert "private provider response" not in str(error.value)
    assert "private-test-key" not in str(error.value)


def test_signup_requires_mail_configuration_when_verification_is_enabled(monkeypatch):
    monkeypatch.setattr(settings, "auth_email_verification_required", True)
    monkeypatch.setattr(settings, "email_provider", "smtp")
    monkeypatch.setattr(settings, "brevo_api_key", SecretStr(""))
    monkeypatch.setattr(settings, "smtp_host", "")
    monkeypatch.setattr(settings, "smtp_username", "")
    monkeypatch.setattr(settings, "smtp_password", SecretStr(""))
    monkeypatch.setattr(settings, "smtp_sender", "")
    monkeypatch.setattr(settings, "smtp_use_tls", True)
    email = f"no-mail-{uuid4().hex}@example.test"

    response = TestClient(app).post(
        "/api/auth/signup",
        json={"name": "No Mail", "email": email, "password": "Practice-Password-123"},
    )
    assert response.status_code == 503
    assert "BREVO_API_KEY" in response.json()["detail"]
    assert "EMAIL_PROVIDER=brevo" in response.json()["detail"]
    assert "SMTP_SENDER" in response.json()["detail"]
    assert "SMTP_HOST=smtp.gmail.com" in response.json()["detail"]
    assert "SMTP_PORT=587" in response.json()["detail"]
    assert "SMTP_USE_TLS=true" in response.json()["detail"]
    with connect() as conn:
        assert conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone() is None


def test_rate_limit_returns_retry_after():
    subject = f"limit-{uuid4().hex}"
    enforce_rate_limit("test-limit", subject, 1, 900)
    with pytest.raises(HTTPException) as error:
        enforce_rate_limit("test-limit", subject, 1, 900)
    assert error.value.status_code == 429
    assert int(error.value.headers["Retry-After"]) > 0


def test_smtp_sender_uses_tls_and_environment_credentials(monkeypatch):
    calls = []

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            calls.append(("connect", host, port, timeout))

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def starttls(self, context):
            calls.append(("starttls", context))

        def login(self, username, password):
            calls.append(("login", username, password))

        def send_message(self, message):
            calls.append(
                (
                    "send",
                    message["From"],
                    message["To"],
                    message["Subject"],
                    message.get_content(),
                )
            )

    monkeypatch.setattr(email_service.settings, "smtp_host", "smtp.gmail.com")
    monkeypatch.setattr(email_service.settings, "smtp_port", 587)
    monkeypatch.setattr(email_service.settings, "smtp_username", "sender@example.test")
    monkeypatch.setattr(email_service.settings, "smtp_password", SecretStr("app-password"))
    monkeypatch.setattr(email_service.settings, "smtp_sender", "sender@example.test")
    monkeypatch.setattr(email_service.settings, "smtp_use_tls", True)
    monkeypatch.setattr(email_service.settings, "smtp_timeout_seconds", 10)
    monkeypatch.setattr(email_service.smtplib, "SMTP", FakeSMTP)

    email_service.send_email("person@example.test", "Test message", "Body")
    assert calls[0] == ("connect", "smtp.gmail.com", 587, 10)
    assert [call[0] for call in calls] == ["connect", "starttls", "login", "send"]
    assert isinstance(calls[1][1], ssl.SSLContext)
    assert calls[2] == ("login", "sender@example.test", "app-password")
    assert calls[-1] == (
        "send",
        "sender@example.test",
        "person@example.test",
        "Test message",
        "Body\n",
    )


@pytest.mark.parametrize(
    "setting_name, missing_value",
    [
        ("smtp_username", ""),
        ("smtp_password", SecretStr("")),
        ("smtp_use_tls", False),
    ],
)
def test_smtp_requires_credentials_and_tls(monkeypatch, setting_name, missing_value):
    monkeypatch.setattr(email_service.settings, "smtp_host", "smtp.gmail.com")
    monkeypatch.setattr(email_service.settings, "smtp_username", "sender@example.test")
    monkeypatch.setattr(email_service.settings, "smtp_password", SecretStr("mock-app-password"))
    monkeypatch.setattr(email_service.settings, "smtp_sender", "sender@example.test")
    monkeypatch.setattr(email_service.settings, "smtp_use_tls", True)
    monkeypatch.setattr(email_service.settings, setting_name, missing_value)

    assert not email_service.is_email_configured()
    with pytest.raises(email_service.EmailDeliveryError) as error:
        email_service.send_email("person@example.test", "Test", "Body")
    assert error.value.category == "configuration"


def test_smtp_authentication_failure_is_sanitized(monkeypatch):
    class FailedLoginSMTP:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def starttls(self, context):
            pass

        def login(self, username, password):
            raise smtplib.SMTPAuthenticationError(535, b"authentication failed")

    monkeypatch.setattr(email_service.settings, "smtp_host", "smtp.gmail.com")
    monkeypatch.setattr(email_service.settings, "smtp_username", "sender@example.test")
    monkeypatch.setattr(email_service.settings, "smtp_password", SecretStr("mock-app-password"))
    monkeypatch.setattr(email_service.settings, "smtp_sender", "sender@example.test")
    monkeypatch.setattr(email_service.settings, "smtp_use_tls", True)
    monkeypatch.setattr(email_service.smtplib, "SMTP", lambda *args, **kwargs: FailedLoginSMTP())

    with pytest.raises(email_service.EmailDeliveryError) as error:
        email_service.send_email("person@example.test", "Test", "Body")

    assert error.value.category == "authentication"
    assert "mock-app-password" not in str(error.value)
    assert "sender@example.test" not in str(error.value)


def test_smtp_delivery_failure_is_classified(monkeypatch):
    class FailedDeliverySMTP:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def starttls(self, context):
            pass

        def login(self, username, password):
            pass

        def send_message(self, message):
            raise smtplib.SMTPDataError(554, b"delivery rejected")

    monkeypatch.setattr(email_service.settings, "smtp_host", "smtp.gmail.com")
    monkeypatch.setattr(email_service.settings, "smtp_username", "sender@example.test")
    monkeypatch.setattr(email_service.settings, "smtp_password", SecretStr("mock-app-password"))
    monkeypatch.setattr(email_service.settings, "smtp_sender", "sender@example.test")
    monkeypatch.setattr(email_service.settings, "smtp_use_tls", True)
    monkeypatch.setattr(email_service.smtplib, "SMTP", lambda *args, **kwargs: FailedDeliverySMTP())

    with pytest.raises(email_service.EmailDeliveryError) as error:
        email_service.send_email("person@example.test", "Test", "Body")

    assert error.value.category == "delivery"
    assert "delivery rejected" not in str(error.value)


def test_signup_delivery_failure_removes_unverified_account(monkeypatch, caplog):
    monkeypatch.setattr(settings, "auth_email_verification_required", True)
    monkeypatch.setattr(settings, "smtp_host", "smtp.gmail.com")
    monkeypatch.setattr(settings, "smtp_username", "smtp-user@example.test")
    monkeypatch.setattr(settings, "smtp_password", SecretStr("mock-app-password"))
    monkeypatch.setattr(settings, "smtp_sender", "smtp-sender@example.test")
    monkeypatch.setattr(settings, "smtp_use_tls", True)
    email = f"signup-mail-failure-{uuid4().hex}@example.test"

    def reject_delivery(*_args):
        raise email_service.EmailDeliveryError("authentication", "SMTP authentication failed.")

    monkeypatch.setattr("app.api.routes.auth.send_email", reject_delivery)
    response = TestClient(app).post(
        "/api/auth/signup",
        json={"name": "Mail Failure", "email": email, "password": "Practice-Password-123"},
    )

    assert response.status_code == 503
    assert "mock-app-password" not in response.text
    assert email not in caplog.text
    assert "authentication" in caplog.text
    with connect() as conn:
        assert conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone() is None


def test_password_reset_mail_failure_is_logged_without_secrets_or_stale_token(monkeypatch, caplog):
    monkeypatch.setattr(settings, "auth_email_verification_required", False)
    monkeypatch.setattr(settings, "smtp_host", "smtp.gmail.com")
    monkeypatch.setattr(settings, "smtp_username", "smtp-user@example.test")
    monkeypatch.setattr(settings, "smtp_password", SecretStr("mock-app-password"))
    monkeypatch.setattr(settings, "smtp_sender", "smtp-sender@example.test")
    monkeypatch.setattr(settings, "smtp_use_tls", True)
    account = TestClient(app)
    email = f"mail-failure-{uuid4().hex}@example.test"
    created = account.post(
        "/api/auth/signup",
        json={"name": "Mail Failure", "email": email, "password": "Practice-Password-123"},
    )
    assert created.status_code == 200

    def reject_delivery(*_args):
        raise email_service.EmailDeliveryError("authentication", "SMTP authentication failed.")

    monkeypatch.setattr("app.api.routes.auth.send_email", reject_delivery)
    response = account.post("/api/auth/password-reset", json={"email": email})

    assert response.status_code == 200
    assert response.json() == {"status": "sent_if_account_exists"}
    assert "authentication" in caplog.text
    assert email not in caplog.text
    assert "mock-app-password" not in caplog.text
    with connect() as conn:
        assert conn.execute(
            "SELECT token_hash FROM account_tokens WHERE purpose = 'password_reset' "
            "AND user_id = (SELECT id FROM users WHERE email = ?)",
            (email,),
        ).fetchone() is None


def test_interview_access_is_scoped_to_account():
    owner = TestClient(app)
    other = TestClient(app)
    owner_email = f"owner-{uuid4().hex}@example.test"
    other_email = f"other-{uuid4().hex}@example.test"
    for session, email in ((owner, owner_email), (other, other_email)):
        response = session.post(
            "/api/auth/signup",
            json={"name": "Account User", "email": email, "password": "Practice-Password-123"},
        )
        assert response.status_code == 200

    created = owner.post(
        "/api/candidates",
        json={"name": "Private Candidate", "target_role": "Developer"},
    )
    interview_id = created.json()["interview_id"]
    assert created.status_code == 200
    assert other.get(f"/api/interviews/{interview_id}/question").status_code == 404
    assert other.delete(f"/api/interviews/{interview_id}").status_code == 404
    assert owner.delete(f"/api/interviews/{interview_id}").status_code == 200


def test_database_migration_adds_interview_owner_without_dropping_data(tmp_path, monkeypatch):
    database_file = tmp_path / "legacy.sqlite"
    with sqlite3.connect(database_file) as conn:
        conn.execute(
            """CREATE TABLE candidates (
               id TEXT PRIMARY KEY, name TEXT NOT NULL, target_role TEXT NOT NULL, created_at TEXT NOT NULL
            )"""
        )
        conn.execute(
            "INSERT INTO candidates (id, name, target_role, created_at) VALUES (?, ?, ?, ?)",
            ("legacy-candidate", "Legacy", "Developer", "2026-01-01T00:00:00Z"),
        )
        conn.execute(
            """CREATE TABLE users (
               id TEXT PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
               password_hash TEXT NOT NULL, created_at TEXT NOT NULL
            )"""
        )
        conn.execute(
            "INSERT INTO users (id, name, email, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
            ("legacy-user", "Legacy User", "legacy@example.test", "existing-hash", "2026-01-01T00:00:00Z"),
        )

    monkeypatch.setattr(settings, "database_url", f"sqlite:///{database_file.as_posix()}")
    init_db()

    with connect() as conn:
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(candidates)")}
        candidate = conn.execute("SELECT * FROM candidates WHERE id = ?", ("legacy-candidate",)).fetchone()
        user = conn.execute("SELECT * FROM users WHERE id = ?", ("legacy-user",)).fetchone()
        user_columns = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
    assert "owner_id" in columns
    assert candidate["name"] == "Legacy"
    assert "email_verified_at" in user_columns
    assert user["email_verified_at"] == "2026-01-01T00:00:00Z"


def test_health_reports_video_configuration_without_secrets(monkeypatch):
    monkeypatch.setattr(settings, "beyond_presence_agent_id", "")
    monkeypatch.setattr(settings, "email_provider", "smtp")
    monkeypatch.setattr(settings, "smtp_host", "")
    monkeypatch.setattr(settings, "smtp_username", "")
    monkeypatch.setattr(settings, "smtp_password", SecretStr(""))
    monkeypatch.setattr(settings, "smtp_sender", "")
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "groq_configured": bool(settings.groq_api_key),
        "email_configured": False,
        "video_configured": False,
    }


def test_health_reports_brevo_configuration_without_exposing_key(monkeypatch):
    monkeypatch.setattr(settings, "email_provider", "brevo")
    monkeypatch.setattr(settings, "brevo_api_key", SecretStr("private-test-key"))
    monkeypatch.setattr(settings, "smtp_sender", "verified@example.test")

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["email_configured"] is True
    assert "private-test-key" not in response.text


def test_health_reports_database_unavailable_without_leaking_details(monkeypatch):
    def unavailable_database():
        raise sqlite3.OperationalError("private database path")

    monkeypatch.setattr("app.main.connect", unavailable_database)
    response = client.get("/api/health")

    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable."}
    assert "private database path" not in response.text


def test_database_uses_sqlite_foreign_keys_and_rejects_unknown_url(monkeypatch):
    with connect() as conn:
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """INSERT INTO resumes
                   (id, candidate_id, original_filename, processing_status, created_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (generate_id(), "missing-candidate", "resume.pdf", "completed", utc_now()),
            )

    monkeypatch.setattr(settings, "database_url", "postgresql://unsupported")
    with pytest.raises(ValueError, match="PostgreSQL"):
        db_path()
    monkeypatch.setattr(settings, "database_url", "mysql://unsupported")
    with pytest.raises(ValueError, match="sqlite:/// or postgresql://"):
        db_path()


def test_create_candidate_validation():
    response = client.post("/api/candidates", json={"name": " ", "target_role": "Developer"})
    assert response.status_code == 422


def test_create_candidate():
    response = client.post(
        "/api/candidates",
        json={"name": "Asha", "target_role": "Python Developer"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "created"
    assert body["interview_id"]


def test_resume_upload_rejects_oversized_file_without_processing():
    candidate = client.post(
        "/api/candidates",
        json={"name": "Size Test", "target_role": "Developer"},
    ).json()
    max_bytes = settings.max_resume_size_mb * 1024 * 1024
    oversized_pdf = b"%PDF-" + b"x" * max_bytes

    try:
        response = client.post(
            f"/api/interviews/{candidate['interview_id']}/resume",
            files={"file": ("large.pdf", oversized_pdf, "application/pdf")},
        )
        assert response.status_code == 400
        assert "size limit" in response.json()["detail"]
    finally:
        client.delete(f"/api/interviews/{candidate['interview_id']}")


def test_report_pdf_escapes_html_like_content():
    candidate = client.post(
        "/api/candidates",
        json={"name": "PDF Test", "target_role": "Developer"},
    ).json()
    interview_id = candidate["interview_id"]
    report = {
        "candidate_name": "<unknown>",
        "target_role": "<script>alert(1)</script>",
        "interview_date": "2026-12-28",
        "interview_mode": "text",
        "overall_score": 80,
        "category_scores": {},
        "strengths": ["<unknown>"],
        "areas_to_improve": ["<unknown>"],
        "question_feedback": [
            {
                "question_id": "<unknown>",
                "question": "<unknown>",
                "score": 4,
                "feedback": "<unknown>",
            }
        ],
        "feedback_disclaimer": "<unknown>",
        "score_disclaimer": "<unknown>",
    }

    with connect() as conn:
        conn.execute(
            """INSERT INTO reports
               (id, interview_id, overall_score, category_scores, strengths, improvements,
                report_json, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                generate_id(),
                interview_id,
                report["overall_score"],
                json_value(report["category_scores"]),
                json_value(report["strengths"]),
                json_value(report["areas_to_improve"]),
                json_value(report),
                utc_now(),
            ),
        )

    try:
        response = client.get(f"/api/interviews/{interview_id}/report/pdf")
        assert response.status_code == 200
        assert response.content.startswith(b"%PDF-")
    finally:
        client.delete(f"/api/interviews/{interview_id}")


def test_video_start_uses_managed_agent_without_text_question_plan(monkeypatch):
    from app.api.routes import interviews as interview_routes

    candidate = client.post(
        "/api/candidates",
        json={"name": "Video Candidate", "target_role": "Developer"},
    ).json()
    with connect() as conn:
        candidate_id = conn.execute(
            "SELECT candidate_id FROM interviews WHERE id=?",
            (candidate["interview_id"],),
        ).fetchone()["candidate_id"]
        conn.execute(
            """INSERT INTO resumes
               (id, candidate_id, original_filename, extracted_text, structured_summary,
                processing_status, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (generate_id(), candidate_id, "resume.pdf", "", "{}", "processed", utc_now()),
        )

    def reject_text_question_plan(*args):
        raise AssertionError("Text question plans should not be generated for video interviews.")

    monkeypatch.setattr(
        interview_routes,
        "video_status",
        lambda: {
            "configured": True,
            "url": "https://bey.chat/agent-123",
            "message": "configured",
        },
    )
    monkeypatch.setattr(interview_routes, "create_question_plan", reject_text_question_plan)
    response = client.post(
        f"/api/interviews/{candidate['interview_id']}/start",
        json={"mode": "video", "question_count": 8, "difficulty": "beginner_to_intermediate"},
    )

    assert response.status_code == 200
    assert response.json()["video_url"] == "https://bey.chat/agent-123"
    assert response.json()["question"] is None
    assert response.json()["progress"]["total"] == 0

    finished = client.post(f"/api/interviews/{candidate['interview_id']}/finish")
    assert finished.status_code == 200
    assert finished.json()["report"] is None
    client.delete(f"/api/interviews/{candidate['interview_id']}")


def test_text_interview_starts_without_video_agent(monkeypatch):
    from app.api.routes import interviews as interview_routes

    monkeypatch.setattr(settings, "beyond_presence_agent_id", "")
    monkeypatch.setattr(
        interview_routes,
        "create_question_plan",
        lambda *args: [{"question_id": "q1", "question": "Describe a project you built."}],
    )
    candidate = client.post(
        "/api/candidates",
        json={"name": "Text Candidate", "target_role": "Developer"},
    ).json()
    with connect() as conn:
        candidate_id = conn.execute(
            "SELECT candidate_id FROM interviews WHERE id=?",
            (candidate["interview_id"],),
        ).fetchone()["candidate_id"]
        conn.execute(
            """INSERT INTO resumes
               (id, candidate_id, original_filename, extracted_text, structured_summary,
                processing_status, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (generate_id(), candidate_id, "resume.pdf", "", "{}", "processed", utc_now()),
        )

    try:
        response = client.post(
            f"/api/interviews/{candidate['interview_id']}/start",
            json={"mode": "text", "question_count": 8, "difficulty": "beginner_to_intermediate"},
        )

        assert response.status_code == 200
        assert response.json()["mode"] == "text"
        assert response.json()["question"]["question_id"] == "q1"
        assert response.json()["video_url"] is None
    finally:
        client.delete(f"/api/interviews/{candidate['interview_id']}")


def test_text_interview_complete_flow_with_mocked_ai(monkeypatch):
    from app.api.routes import interviews as interview_routes
    from app.api.routes import resumes as resume_routes
    import fitz

    candidate = client.post(
        "/api/candidates",
        json={"name": "Flow Candidate", "target_role": "Python Developer"},
    ).json()
    interview_id = candidate["interview_id"]
    document = fitz.open()
    document.new_page().insert_text((72, 72), "Python developer with FastAPI experience.")
    resume_pdf = document.tobytes()
    document.close()
    monkeypatch.setattr(
        resume_routes,
        "analyze_resume",
        lambda text: {"skills": ["Python", "FastAPI"], "education": [], "experience": [], "projects": []},
    )
    uploaded = client.post(
        f"/api/interviews/{interview_id}/resume",
        files={"file": ("resume.pdf", resume_pdf, "application/pdf")},
    )
    assert uploaded.status_code == 200
    assert uploaded.json()["extraction_succeeded"] is True
    assert uploaded.json()["summary"]["skills"] == ["Python", "FastAPI"]
    with connect() as conn:
        stored_resume = conn.execute(
            """SELECT extracted_text, structured_summary FROM resumes
               WHERE candidate_id = (SELECT candidate_id FROM interviews WHERE id = ?)""",
            (interview_id,),
        ).fetchone()
    assert "FastAPI experience" in stored_resume["extracted_text"]

    monkeypatch.setattr(
        interview_routes,
        "create_question_plan",
        lambda *args: [{"question_id": "Q1", "text": "Describe a Python project.", "category": "technical"}],
    )
    monkeypatch.setattr(
        interview_routes.GroqService,
        "evaluate_answer",
        lambda *args: {
            "score": 4,
            "category_scores": {
                "technical_correctness": 4,
                "role_relevance": 4,
                "problem_solving": 4,
                "communication": 4,
                "examples": 4,
            },
            "strengths": ["Clear project explanation"],
            "improvements": ["Add measurable outcomes"],
            "feedback": "Good structured response.",
        },
    )

    try:
        started = client.post(
            f"/api/interviews/{interview_id}/start",
            json={"mode": "text", "question_count": 1, "difficulty": "beginner_to_intermediate"},
        )
        assert started.status_code == 200
        assert started.json()["question"]["text"] == "Describe a Python project."

        answered = client.post(
            f"/api/interviews/{interview_id}/answer",
            json={"question_id": "Q1", "answer": "I built a small Python API."},
        )
        assert answered.status_code == 200
        assert answered.json()["next_question"] is None

        finished = client.post(f"/api/interviews/{interview_id}/finish")
        assert finished.status_code == 200
        report = finished.json()["report"]
        assert report["answered_count"] == 1
        assert report["overall_score"] == 80
        assert client.get(f"/api/interviews/{interview_id}/report").status_code == 200
        pdf = client.get(f"/api/interviews/{interview_id}/report/pdf")
        assert pdf.status_code == 200
        assert pdf.content.startswith(b"%PDF-")
    finally:
        client.delete(f"/api/interviews/{interview_id}")


def test_video_start_returns_a_friendly_error_when_agent_is_missing(monkeypatch, caplog):
    monkeypatch.setattr(settings, "beyond_presence_agent_id", "")
    candidate = client.post(
        "/api/candidates",
        json={"name": "Video Candidate", "target_role": "Developer"},
    ).json()
    with connect() as conn:
        candidate_id = conn.execute(
            "SELECT candidate_id FROM interviews WHERE id=?",
            (candidate["interview_id"],),
        ).fetchone()["candidate_id"]
        conn.execute(
            """INSERT INTO resumes
               (id, candidate_id, original_filename, extracted_text, structured_summary,
                processing_status, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (generate_id(), candidate_id, "resume.pdf", "", "{}", "processed", utc_now()),
        )

    try:
        with caplog.at_level("WARNING", logger="app.services.video_service"):
            response = client.post(
                f"/api/interviews/{candidate['interview_id']}/start",
                json={"mode": "video", "question_count": 8, "difficulty": "beginner_to_intermediate"},
            )

        assert response.status_code == 409
        assert "choose Text Interview" in response.json()["detail"]
        assert "BEYOND_PRESENCE_AGENT_ID" in caplog.text
    finally:
        client.delete(f"/api/interviews/{candidate['interview_id']}")
