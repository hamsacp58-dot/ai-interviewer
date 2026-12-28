import secrets
from pathlib import Path
from uuid import uuid4


def generate_id() -> str:
    return uuid4().hex


def safe_upload_name(original_filename: str) -> str:
    suffix = Path(original_filename or "").suffix.lower()
    if suffix != ".pdf":
        suffix = ".pdf"
    return f"{secrets.token_hex(16)}{suffix}"

