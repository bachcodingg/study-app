"""Email outbox: queued in the request's transaction, sent after it commits.

Nothing is sent for work that was rolled back. A failed send is retried by the next
delivery, until the email is older than `MAX_AGE` (sign-in links expire anyway). The
body is erased once sent, so the table never holds a usable sign-in link for long.
"""

from __future__ import annotations

import logging
import smtplib
import ssl
import threading
import uuid
from datetime import datetime, timedelta
from email.message import EmailMessage

from sqlalchemy import DateTime, Integer, String, Text, Uuid, event, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.core.db import Base, SessionLocal, now
from app.core.settings import settings

log = logging.getLogger("rehearse.mail")

MAX_ATTEMPTS = 5
MAX_AGE = timedelta(minutes=30)

# REHEARSE_MAIL=memory (tests): every sent email lands here.
SENT: list[dict] = []

_lock = threading.Lock()


class Email(Base):
    __tablename__ = "email"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    to_address: Mapped[str] = mapped_column(String(254))
    kind: Mapped[str] = mapped_column(String(30))
    subject: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(String(500))


def queue(db: Session, to: str, kind: str, subject: str, body: str) -> Email:
    email = Email(to_address=to, kind=kind, subject=subject, body=body, attempts=0)
    db.add(email)
    if not db.info.get("mail_hook"):
        db.info["mail_hook"] = True
        event.listen(db, "after_commit", _after_commit, once=True)
    return email


def _after_commit(db: Session) -> None:
    db.info.pop("mail_hook", None)
    if settings.mail == "smtp":
        # Don't keep the request waiting on the mail server.
        threading.Thread(target=deliver_pending, name="mail", daemon=True).start()
    else:
        deliver_pending()


def _send(email: Email) -> None:
    if settings.mail == "memory":
        SENT.append(
            {
                "to": email.to_address,
                "kind": email.kind,
                "subject": email.subject,
                "body": email.body,
            }
        )
        return
    if settings.mail == "log":
        log.warning("email to %s: %s\n%s", email.to_address, email.subject, email.body)
        return
    msg = EmailMessage()
    msg["From"] = settings.mail_from
    msg["To"] = email.to_address
    msg["Subject"] = email.subject
    msg.set_content(email.body)
    context = ssl.create_default_context()
    if settings.smtp_tls == "ssl":
        smtp: smtplib.SMTP = smtplib.SMTP_SSL(
            settings.smtp_host, settings.smtp_port, context=context, timeout=20
        )
    else:
        smtp = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20)
    with smtp:
        if settings.smtp_tls == "starttls":
            smtp.starttls(context=context)
        if settings.smtp_user:
            smtp.login(settings.smtp_user, settings.smtp_password or "")
        smtp.send_message(msg)


def deliver_pending(limit: int = 50) -> int:
    """Send queued emails, oldest first. Returns how many were sent."""
    sent = 0
    with _lock, SessionLocal() as db:
        rows = db.scalars(
            select(Email)
            .where(
                Email.sent_at.is_(None),
                Email.attempts < MAX_ATTEMPTS,
                Email.created_at > now() - MAX_AGE,
            )
            .order_by(Email.created_at)
            .limit(limit)
        ).all()
        for email in rows:
            email.attempts += 1
            try:
                _send(email)
            except Exception as e:  # any mail failure is retried by the next delivery
                email.error = f"{type(e).__name__}: {e}"[:500]
                log.warning(
                    "email %s failed (attempt %d): %s", email.id, email.attempts, email.error
                )
            else:
                email.sent_at, email.error, email.body = now(), None, ""
                sent += 1
            db.commit()
    return sent
