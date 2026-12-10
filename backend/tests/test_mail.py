from datetime import timedelta

from app.core import mail
from app.core.db import SessionLocal, now


def test_sent_only_after_commit():
    with SessionLocal() as db:
        mail.queue(db, "a@example.org", "test", "Hello", "Body")
        assert mail.SENT == []
        db.commit()
    assert [m["to"] for m in mail.SENT] == ["a@example.org"]


def test_nothing_sent_when_rolled_back():
    with SessionLocal() as db:
        mail.queue(db, "a@example.org", "test", "Hello", "Body")
        db.rollback()
    assert mail.deliver_pending() == 0
    assert mail.SENT == []


def test_body_erased_once_sent():
    with SessionLocal() as db:
        email = mail.queue(db, "a@example.org", "test", "Hello", "secret link")
        db.commit()
        db.refresh(email)
        assert email.body == ""
        assert email.sent_at is not None


def test_failures_retried_but_old_emails_dropped(monkeypatch):
    def boom(_):
        raise OSError("mail server down")

    monkeypatch.setattr(mail, "_send", boom)
    with SessionLocal() as db:
        email = mail.queue(db, "a@example.org", "test", "Hello", "Body")
        db.commit()
        db.refresh(email)
        assert email.attempts == 1 and "mail server down" in email.error
        email.created_at = now() - mail.MAX_AGE - timedelta(minutes=1)
        db.commit()
    monkeypatch.undo()
    assert mail.deliver_pending() == 0
