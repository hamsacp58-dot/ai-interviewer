import smtplib
import ssl
from email.message import EmailMessage

from app.core.config import settings


class EmailDeliveryError(Exception):
    pass


def is_email_configured() -> bool:
    return bool(settings.smtp_host.strip() and settings.smtp_sender.strip())


def send_email(recipient: str, subject: str, body: str) -> None:
    username = settings.smtp_username.strip()
    password = settings.smtp_password.get_secret_value()
    if not is_email_configured() or bool(username) != bool(password):
        raise EmailDeliveryError("Email delivery is not configured.")

    message = EmailMessage()
    message["From"] = settings.smtp_sender.strip()
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body)

    try:
        with smtplib.SMTP(
            settings.smtp_host.strip(),
            settings.smtp_port,
            timeout=settings.smtp_timeout_seconds,
        ) as server:
            if settings.smtp_use_tls:
                server.starttls(context=ssl.create_default_context())
            if username:
                server.login(username, password)
            server.send_message(message)
    except (OSError, smtplib.SMTPException) as exc:
        raise EmailDeliveryError("Email delivery failed. Please try again later.") from exc
