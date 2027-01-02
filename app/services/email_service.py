import json
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import parseaddr
from typing import Literal
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.core.config import settings

BREVO_EMAIL_URL = "https://api.brevo.com/v3/smtp/email"


class EmailDeliveryError(Exception):
    def __init__(
        self,
        category: Literal["configuration", "authentication", "delivery"],
        message: str,
    ):
        super().__init__(message)
        self.category = category


def is_email_configured() -> bool:
    provider = settings.email_provider.strip().lower()
    if provider == "brevo":
        return bool(
            settings.brevo_api_key.get_secret_value().strip()
            and settings.smtp_sender.strip()
        )
    if provider == "smtp":
        return bool(
            settings.smtp_host.strip()
            and settings.smtp_username.strip()
            and settings.smtp_password.get_secret_value().strip()
            and settings.smtp_sender.strip()
            and settings.smtp_use_tls
        )
    return False


def send_email(recipient: str, subject: str, body: str) -> None:
    if not is_email_configured():
        raise EmailDeliveryError(
            "configuration",
            "Email delivery is not configured for the selected provider.",
        )

    sender = settings.smtp_sender.strip()

    try:
        _, sender_address = parseaddr(sender)
        _, recipient_address = parseaddr(recipient)
        if (
            "\r" in sender
            or "\n" in sender
            or not sender_address
            or "@" not in sender_address
            or not recipient_address
            or "@" not in recipient_address
        ):
            raise ValueError("Invalid email sender or recipient.")

        provider = settings.email_provider.strip().lower()
        if provider == "brevo":
            _send_brevo_email(sender_address, recipient_address, subject, body)
            return

        username = settings.smtp_username.strip()
        password = settings.smtp_password.get_secret_value().strip()
        message = EmailMessage()
        message["From"] = sender
        message["To"] = recipient
        message["Subject"] = subject
        message.set_content(body)

        with smtplib.SMTP(
            settings.smtp_host.strip(),
            settings.smtp_port,
            timeout=settings.smtp_timeout_seconds,
        ) as server:
            server.starttls(context=ssl.create_default_context())
            server.login(username, password)
            server.send_message(message)
    except smtplib.SMTPAuthenticationError as exc:
        raise EmailDeliveryError(
            "authentication",
            "SMTP authentication failed. Check the Gmail account and App Password.",
        ) from exc
    except (OSError, smtplib.SMTPException) as exc:
        raise EmailDeliveryError(
            "delivery",
            "Email delivery failed. Please try again later.",
        ) from exc
    except ValueError as exc:
        raise EmailDeliveryError(
            "configuration",
            "Email message configuration is invalid.",
        ) from exc


def _send_brevo_email(sender: str, recipient: str, subject: str, body: str) -> None:
    request = Request(
        BREVO_EMAIL_URL,
        data=json.dumps(
            {
                "sender": {"email": sender},
                "to": [{"email": recipient}],
                "subject": subject,
                "textContent": body,
            }
        ).encode("utf-8"),
        headers={
            "accept": "application/json",
            "api-key": settings.brevo_api_key.get_secret_value().strip(),
            "content-type": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=settings.smtp_timeout_seconds) as response:
            if not 200 <= response.status < 300:
                raise EmailDeliveryError(
                    "delivery",
                    f"Email provider rejected the request (HTTP {response.status}).",
                )
    except HTTPError as exc:
        category = "authentication" if exc.code in (401, 403) else "delivery"
        raise EmailDeliveryError(
            category,
            (
                "Email provider authentication failed. Check BREVO_API_KEY."
                if category == "authentication"
                else f"Email provider rejected the request (HTTP {exc.code})."
            ),
        ) from exc
    except (TimeoutError, URLError, OSError) as exc:
        raise EmailDeliveryError(
            "delivery",
            "Could not reach the email provider. Please try again later.",
        ) from exc
