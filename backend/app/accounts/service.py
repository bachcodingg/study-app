"""Sign-in by email: one email, holding a link and a six-digit code.

The link is for opening the email on the device you sign in on. The code is for the
other cases: email on the phone, app on the laptop, or the app installed on a phone
home screen, which does not share cookies with the phone's browser.

Signing in and signing up are the same step: an unknown address gets an account once it
proves it can read its email. So nothing here tells anyone whether an address has one.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time
import uuid
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session as DbSession

from app.accounts.models import LoginRequest, Session, User
from app.core import mail
from app.core.db import aware, now
from app.core.settings import settings

MAX_EMAILS_PER_ADDRESS = 5  # per hour
MAX_REQUESTS_PER_IP = 30  # per hour, in memory (one web process)
MAX_CODE_ATTEMPTS = 5
SESSION_REFRESH = timedelta(days=1)


class SignInError(Exception):
    """Shown to the person as it is."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _code_hash(request_id: uuid.UUID, code: str) -> str:
    # Keyed, because a six-digit code is easy to guess from a plain hash.
    msg = f"{request_id}:{code}".encode()
    return hmac.new(settings.secret_key.encode(), msg, hashlib.sha256).hexdigest()


def normalise_email(value: str) -> str:
    email = value.strip().lower()
    local, _, domain = email.partition("@")
    if not local or "." not in domain or len(email) > 254 or any(c.isspace() for c in email):
        raise SignInError("Enter a valid email address", 422)
    return email


# --------------------------------------------------------------------------- rate limit by IP

_by_ip: dict[str, deque[float]] = defaultdict(deque)
_ip_lock = threading.Lock()


def _allow_ip(ip: str | None) -> bool:
    if not ip:
        return True
    t = time.monotonic()
    with _ip_lock:
        q = _by_ip[ip]
        while q and q[0] < t - 3600:
            q.popleft()
        if len(q) >= MAX_REQUESTS_PER_IP:
            return False
        q.append(t)
        return True


# --------------------------------------------------------------------------- sign-in


def start_sign_in(db: DbSession, raw_email: str, ip: str | None = None) -> uuid.UUID:
    """Email a link and a code. Returns the request id, which the code is typed against."""
    email = normalise_email(raw_email)
    if not _allow_ip(ip):
        raise SignInError("Too many sign-in attempts from here. Try again in an hour.", 429)
    recent = db.scalar(
        select(func.count())
        .select_from(LoginRequest)
        .where(LoginRequest.email == email, LoginRequest.created_at > now() - timedelta(hours=1))
    )
    if recent >= MAX_EMAILS_PER_ADDRESS:
        raise SignInError("Too many sign-in emails to this address. Try again in an hour.", 429)
    purge_expired(db)

    link_token = secrets.token_urlsafe(32)
    code = f"{secrets.randbelow(10**6):06d}"
    request = LoginRequest(
        id=uuid.uuid4(),
        email=email,
        link_hash=_sha256(link_token),
        code_attempts=0,
        expires_at=now() + timedelta(minutes=settings.link_minutes),
    )
    request.code_hash = _code_hash(request.id, code)
    db.add(request)
    # After '#', the token never reaches a server log or another site's Referer.
    link = f"{settings.public_url}/sign-in#t={link_token}"
    mail.queue(
        db,
        email,
        "sign_in",
        "Sign in to Rehearse",
        f"Open this link to sign in to Rehearse:\n\n{link}\n\n"
        f"Or type this code: {code[:3]} {code[3:]}\n\n"
        f"Both work once, for the next {settings.link_minutes} minutes.\n"
        "If you did not ask to sign in, ignore this email. Nobody can sign in without it.\n",
    )
    db.commit()
    return request.id


def _usable(request: LoginRequest | None) -> LoginRequest:
    if request is None or request.used_at is not None or aware(request.expires_at) <= now():
        raise SignInError("This sign-in link or code has expired. Ask for a new one.")
    return request


def request_for_link(db: DbSession, token: str) -> LoginRequest:
    found = db.scalars(select(LoginRequest).where(LoginRequest.link_hash == _sha256(token))).first()
    return _usable(found)


def request_for_code(db: DbSession, request_id: uuid.UUID, code: str) -> LoginRequest:
    request = _usable(db.get(LoginRequest, request_id))
    if request.code_attempts >= MAX_CODE_ATTEMPTS:
        raise SignInError("Too many wrong codes. Ask for a new email.")
    code = "".join(c for c in code if c.isdigit())
    if not hmac.compare_digest(request.code_hash, _code_hash(request.id, code)):
        request.code_attempts += 1
        db.commit()
        left = MAX_CODE_ATTEMPTS - request.code_attempts
        if left == 0:
            raise SignInError("Too many wrong codes. Ask for a new email.")
        raise SignInError(f"That code is not right. {left} {'try' if left == 1 else 'tries'} left.")
    return request


@dataclass
class SignedIn:
    user: User
    token: str
    new_account: bool


def finish_sign_in(db: DbSession, request: LoginRequest) -> SignedIn:
    """Use up the request (and any other open ones for the address), open a session."""
    db.execute(
        update(LoginRequest)
        .where(LoginRequest.email == request.email, LoginRequest.used_at.is_(None))
        .values(used_at=now())
    )
    user = db.scalars(select(User).where(User.email == request.email)).first()
    new_account = user is None
    if user is None:
        user = User(email=request.email)
        db.add(user)
        db.flush()
    token = secrets.token_urlsafe(32)
    db.add(
        Session(
            user_id=user.id,
            token_hash=_sha256(token),
            expires_at=now() + timedelta(days=settings.session_days),
        )
    )
    db.commit()
    return SignedIn(user, token, new_account)


# --------------------------------------------------------------------------- sessions


def session_for(db: DbSession, token: str) -> Session | None:
    """The live session for a cookie, extended once a day while it is used."""
    session = db.scalars(select(Session).where(Session.token_hash == _sha256(token))).first()
    if session is None or aware(session.expires_at) <= now():
        return None
    if aware(session.last_seen_at) < now() - SESSION_REFRESH:
        session.last_seen_at = now()
        session.expires_at = now() + timedelta(days=settings.session_days)
        db.commit()
    return session


def end_session(db: DbSession, token: str) -> None:
    db.execute(delete(Session).where(Session.token_hash == _sha256(token)))
    db.commit()


def purge_expired(db: DbSession) -> None:
    cutoff = now()
    db.execute(delete(LoginRequest).where(LoginRequest.expires_at < cutoff - timedelta(days=1)))
    db.execute(delete(Session).where(Session.expires_at < cutoff))
