import smtplib
import ssl
from email.message import EmailMessage
from email.utils import parseaddr
from typing import Literal

from app.core.config import settings


class EmailDeliveryError(Exception):
    def __init__(
        self,
        category: Literal["configuration", "authentication", "delivery"],
        message: str,
    ):
        super().__init__(message)
        self.category = category


def is_email_configured() -> bool:
    return bool(
        settings.smtp_host.strip()
        and settings.smtp_username.strip()
        and settings.smtp_password.get_secret_value().strip()
        and settings.smtp_sender.strip()
        and settings.smtp_use_tls
    )


def send_email(recipient: str, subject: str, body: str) -> None:
    if not is_email_configured():
        raise EmailDeliveryError("configuration", "Email delivery is not configured.")

    username = settings.smtp_username.strip()
    password = settings.smtp_password.get_secret_value().strip()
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
