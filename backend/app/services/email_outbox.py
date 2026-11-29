import json
import logging
import smtplib
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path
from typing import Any
from uuid import uuid4

from app.core.config import settings

logger = logging.getLogger("afterclass.email")


class EmailDeliveryError(RuntimeError):
    """Raised when an email provider fails to deliver a message."""


class EmailService(ABC):
    """Abstract email interface so local outbox can be swapped for SMTP/SES later."""

    @abstractmethod
    def send_verification_email(
        self, to_email: str, code: str, verify_url: str, campus_name: str
    ) -> dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def send_password_reset_email(
        self, to_email: str, code: str, reset_url: str | None = None
    ) -> dict[str, Any]:
        raise NotImplementedError


class LocalEmailOutboxService(EmailService):
    """Writes emails to local filesystem outbox for offline/localhost development."""

    def __init__(self, outbox_dir: Path | None = None) -> None:
        self.outbox_dir = outbox_dir or settings.email_outbox_path
        self.outbox_dir.mkdir(parents=True, exist_ok=True)

    def send_verification_email(
        self, to_email: str, code: str, verify_url: str, campus_name: str
    ) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        msg_id = f"{now.strftime('%Y%m%dT%H%M%S')}_{uuid4().hex[:8]}"
        subject = f"Verify your {campus_name} email for AfterClass"
        body_text = (
            f"Welcome to AfterClass — Something more than attendance.\n\n"
            f"Your verification code is: {code}\n"
            f"Or open this verification link: {verify_url}\n\n"
            f"This code expires in 30 minutes."
        )
        record = {
            "id": msg_id,
            "to": to_email,
            "subject": subject,
            "code": code,
            "verify_url": verify_url,
            "campus_name": campus_name,
            "body_text": body_text,
            "created_at": now.isoformat(),
        }
        json_path = self.outbox_dir / f"{msg_id}.json"
        json_path.write_text(json.dumps(record, indent=2), encoding="utf-8")
        return record

    def send_password_reset_email(
        self, to_email: str, code: str, reset_url: str | None = None
    ) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        msg_id = f"{now.strftime('%Y%m%dT%H%M%S')}_reset_{uuid4().hex[:8]}"
        subject = "AfterClass Password Reset Code"
        link_line = f"\nOr open this reset link: {reset_url}" if reset_url else ""
        body_text = (
            f"You requested a password reset for AfterClass.\n\n"
            f"Your 6-digit reset code is: {code}{link_line}\n\n"
            f"This code expires in 30 minutes."
        )
        record = {
            "id": msg_id,
            "to": to_email,
            "subject": subject,
            "code": code,
            "reset_url": reset_url,
            "body_text": body_text,
            "created_at": now.isoformat(),
        }
        json_path = self.outbox_dir / f"{msg_id}.json"
        json_path.write_text(json.dumps(record, indent=2), encoding="utf-8")
        return record

    def list_emails(self, to_email: str | None = None, limit: int = 20) -> list[dict[str, Any]]:
        files = sorted(self.outbox_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        results: list[dict[str, Any]] = []
        for f in files:
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
            except Exception:
                continue
            if to_email and data.get("to", "").lower() != to_email.lower():
                continue
            results.append(data)
            if len(results) >= limit:
                break
        return results


class SMTPEmailService(EmailService):
    """Configurable SMTP transactional email adapter for staging and closed beta."""

    def _deliver(self, to_email: str, subject: str, body_text: str) -> dict[str, Any]:
        if not settings.SMTP_HOST.strip() or not settings.SMTP_FROM.strip():
            raise EmailDeliveryError("SMTP delivery is not configured.")

        message = EmailMessage()
        message["From"] = settings.SMTP_FROM
        message["To"] = to_email
        message["Subject"] = subject
        message.set_content(body_text)

        try:
            if settings.SMTP_PORT == 465 and not settings.SMTP_USE_TLS:
                with smtplib.SMTP_SSL(
                    settings.SMTP_HOST,
                    settings.SMTP_PORT,
                    timeout=settings.SMTP_TIMEOUT_SECONDS,
                ) as smtp:
                    if settings.SMTP_USER:
                        smtp.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                    smtp.send_message(message)
            else:
                with smtplib.SMTP(
                    settings.SMTP_HOST,
                    settings.SMTP_PORT,
                    timeout=settings.SMTP_TIMEOUT_SECONDS,
                ) as smtp:
                    if settings.SMTP_USE_TLS:
                        smtp.starttls()
                    if settings.SMTP_USER:
                        smtp.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                    smtp.send_message(message)
        except Exception as exc:
            # Never log verification codes, tokens, or SMTP credentials.
            logger.error("SMTP delivery failed", extra={"extra_data": {"error_type": type(exc).__name__}})
            raise EmailDeliveryError("Unable to send email at this time.") from exc

        logger.info("Verification/recovery email dispatched via SMTP")
        return {"id": f"smtp_{uuid4().hex[:12]}", "to": to_email, "subject": subject}

    def send_verification_email(
        self, to_email: str, code: str, verify_url: str, campus_name: str
    ) -> dict[str, Any]:
        subject = f"Verify your {campus_name} email for AfterClass"
        body_text = (
            f"Welcome to AfterClass — Something more than attendance.\n\n"
            f"Your verification code is: {code}\n"
            f"Or open this verification link: {verify_url}\n\n"
            f"This single-use link expires in 30 minutes."
        )
        return self._deliver(to_email, subject, body_text)

    def send_password_reset_email(
        self, to_email: str, code: str, reset_url: str | None = None
    ) -> dict[str, Any]:
        subject = "AfterClass Password Reset Code"
        link_line = f"\nOr open this reset link: {reset_url}" if reset_url else ""
        body_text = (
            f"You requested a password reset for AfterClass.\n\n"
            f"Your 6-digit reset code is: {code}{link_line}\n\n"
            f"This single-use code expires in 30 minutes."
        )
        return self._deliver(to_email, subject, body_text)


email_service = LocalEmailOutboxService()
smtp_email_service = SMTPEmailService()


def get_email_service() -> EmailService:
    """Return configured email provider; production never falls back to local outbox."""
    if settings.EMAIL_PROVIDER == "smtp":
        return smtp_email_service
    if settings.is_production:
        raise EmailDeliveryError("Simulated local outbox is disabled in production.")
    return email_service
