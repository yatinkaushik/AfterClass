import json
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from app.core.config import settings


class EmailService(ABC):
    """Abstract email interface so local outbox can be swapped for SMTP/SES later."""

    @abstractmethod
    def send_verification_email(
        self, to_email: str, code: str, verify_url: str, campus_name: str
    ) -> dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def send_password_reset_email(
        self, to_email: str, code: str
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

    def send_password_reset_email(self, to_email: str, code: str) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        msg_id = f"{now.strftime('%Y%m%dT%H%M%S')}_reset_{uuid4().hex[:8]}"
        subject = "AfterClass Password Reset Code"
        body_text = (
            f"You requested a password reset for AfterClass.\n\n"
            f"Your 6-digit reset code is: {code}\n\n"
            f"This code expires in 30 minutes."
        )
        record = {
            "id": msg_id,
            "to": to_email,
            "subject": subject,
            "code": code,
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


email_service = LocalEmailOutboxService()
