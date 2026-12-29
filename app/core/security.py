import secrets
import hashlib
from pathlib import Path
from uuid import uuid4


PASSWORD_ITERATIONS = 600_000


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        PASSWORD_ITERATIONS,
    ).hex()
    return f"pbkdf2_sha256${PASSWORD_ITERATIONS}${salt}${digest}"


def verify_password(password: str, password_hash: str) -> bool:
    try:
        algorithm, iterations_text, salt, expected = password_hash.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        iterations = int(iterations_text)
        digest = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt.encode("utf-8"),
            iterations,
        ).hex()
        return secrets.compare_digest(digest, expected)
    except (ValueError, AttributeError):
        return False


def generate_id() -> str:
    return uuid4().hex


def safe_upload_name(original_filename: str) -> str:
    suffix = Path(original_filename or "").suffix.lower()
    if suffix != ".pdf":
        suffix = ".pdf"
    return f"{secrets.token_hex(16)}{suffix}"

