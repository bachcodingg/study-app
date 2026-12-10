import re
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.accounts import service
from app.accounts.deps import COOKIE
from app.accounts.models import LoginRequest, Session, User
from app.core import mail
from app.core.db import SessionLocal, now


@pytest.fixture(autouse=True)
def no_ip_limit(monkeypatch):
    monkeypatch.setattr(service, "_by_ip", service.defaultdict(service.deque))


def ask(client, email="ada@example.org"):
    r = client.post("/api/v1/auth/link", json={"email": email})
    assert r.status_code == 202, r.text
    body = mail.SENT[-1]["body"]
    token = re.search(r"/sign-in#t=(\S+)", body).group(1)
    code = re.search(r"code: (\d{3} \d{3})", body).group(1)
    return r.json()["request_id"], token, code


def test_link_signs_in_and_creates_the_account(client):
    _, token, _ = ask(client, "  Ada@Example.org ")
    assert mail.SENT[-1]["to"] == "ada@example.org"

    r = client.post("/api/v1/auth/verify", json={"token": token})
    assert r.status_code == 200, r.text
    assert r.json()["new_account"] is True
    assert r.json()["user"]["needs_welcome"] is True
    assert COOKIE in r.cookies
    assert "httponly" in r.headers["set-cookie"].lower()

    assert client.get("/api/v1/me").json()["email"] == "ada@example.org"


def test_second_sign_in_finds_the_same_account(client):
    _, token, _ = ask(client)
    first = client.post("/api/v1/auth/verify", json={"token": token}).json()["user"]["id"]
    client.cookies.clear()
    _, token, _ = ask(client)
    r = client.post("/api/v1/auth/verify", json={"token": token}).json()
    assert r["new_account"] is False and r["user"]["id"] == first


def test_code_signs_in(client):
    request_id, _, code = ask(client)
    r = client.post("/api/v1/auth/verify", json={"request_id": request_id, "code": code})
    assert r.status_code == 200, r.text
    assert client.get("/api/v1/me").status_code == 200


def test_link_works_once(client):
    _, token, _ = ask(client)
    assert client.post("/api/v1/auth/verify", json={"token": token}).status_code == 200
    r = client.post("/api/v1/auth/verify", json={"token": token})
    assert r.status_code == 400 and "expired" in r.json()["detail"]


def test_signing_in_uses_up_every_open_email(client):
    _, old_token, _ = ask(client)
    _, token, _ = ask(client)
    assert client.post("/api/v1/auth/verify", json={"token": token}).status_code == 200
    assert client.post("/api/v1/auth/verify", json={"token": old_token}).status_code == 400


def test_expired_link_refused(client):
    _, token, _ = ask(client)
    with SessionLocal() as db:
        for req in db.scalars(select(LoginRequest)):
            req.expires_at = now() - timedelta(seconds=1)
        db.commit()
    assert client.post("/api/v1/auth/verify", json={"token": token}).status_code == 400


def test_five_wrong_codes_lock_the_email(client):
    request_id, _, code = ask(client)
    wrong = "000000" if code.replace(" ", "") != "000000" else "111111"
    for _ in range(4):
        r = client.post("/api/v1/auth/verify", json={"request_id": request_id, "code": wrong})
        assert r.status_code == 400 and "left" in r.json()["detail"]
    r = client.post("/api/v1/auth/verify", json={"request_id": request_id, "code": wrong})
    assert "Too many" in r.json()["detail"]
    r = client.post("/api/v1/auth/verify", json={"request_id": request_id, "code": code})
    assert r.status_code == 400, "the right code no longer works either"


def test_unknown_request_id_refused(client):
    r = client.post("/api/v1/auth/verify", json={"request_id": str(uuid.uuid4()), "code": "1"})
    assert r.status_code == 400


def test_verify_needs_one_way(client):
    assert client.post("/api/v1/auth/verify", json={}).status_code == 422
    r = client.post(
        "/api/v1/auth/verify",
        json={"token": "x" * 30, "request_id": str(uuid.uuid4()), "code": "123456"},
    )
    assert r.status_code == 422


def test_bad_email_refused(client):
    for bad in ["", "ada", "ada@", "ada@example", "a da@example.org"]:
        assert client.post("/api/v1/auth/link", json={"email": bad}).status_code == 422, bad


def test_too_many_emails_to_one_address(client):
    for _ in range(service.MAX_EMAILS_PER_ADDRESS):
        ask(client)
    r = client.post("/api/v1/auth/link", json={"email": "ada@example.org"})
    assert r.status_code == 429
    assert len(mail.SENT) == service.MAX_EMAILS_PER_ADDRESS


def test_too_many_requests_from_one_ip(client):
    for i in range(service.MAX_REQUESTS_PER_IP):
        client.post("/api/v1/auth/link", json={"email": f"p{i}@example.org"})
    r = client.post("/api/v1/auth/link", json={"email": "late@example.org"})
    assert r.status_code == 429


def test_only_hashes_are_stored(client):
    request_id, token, code = ask(client)
    client.post("/api/v1/auth/verify", json={"token": token})
    session_cookie = client.cookies[COOKIE]
    with SessionLocal() as db:
        req = db.get(LoginRequest, uuid.UUID(request_id))
        stored = {req.link_hash, req.code_hash, *db.scalars(select(Session.token_hash))}
    for secret in (token, code.replace(" ", ""), session_cookie):
        assert all(secret not in value for value in stored)


def test_not_signed_in(client):
    assert client.get("/api/v1/me").status_code == 401
    client.cookies.set(COOKIE, "made-up")
    assert client.get("/api/v1/me").status_code == 401


def test_expired_session_refused(client):
    _, token, _ = ask(client)
    client.post("/api/v1/auth/verify", json={"token": token})
    with SessionLocal() as db:
        for s in db.scalars(select(Session)):
            s.expires_at = now() - timedelta(seconds=1)
        db.commit()
    assert client.get("/api/v1/me").status_code == 401


def test_session_extended_while_used(client):
    _, token, _ = ask(client)
    client.post("/api/v1/auth/verify", json={"token": token})
    with SessionLocal() as db:
        s = db.scalars(select(Session)).one()
        s.last_seen_at = now() - timedelta(days=2)
        s.expires_at = now() + timedelta(days=1)
        db.commit()
    assert client.get("/api/v1/me").status_code == 200
    with SessionLocal() as db:
        s = db.scalars(select(Session)).one()
        assert service.aware(s.expires_at) > now() + timedelta(days=29)


def test_logout(client):
    _, token, _ = ask(client)
    client.post("/api/v1/auth/verify", json={"token": token})
    cookie = client.cookies[COOKIE]
    assert client.post("/api/v1/auth/logout").status_code == 204
    client.cookies.set(COOKIE, cookie)  # an old copy of the cookie no longer works
    assert client.get("/api/v1/me").status_code == 401


def test_welcome_step(client):
    _, token, _ = ask(client)
    client.post("/api/v1/auth/verify", json={"token": token})

    r = client.patch("/api/v1/me", json={"first_name": "  Ada  ", "timezone": "Europe/Helsinki"})
    assert r.json()["first_name"] == "Ada" and r.json()["needs_welcome"] is True

    r = client.patch("/api/v1/me", json={"adult": True})
    assert r.json()["adult_confirmed"] is True and r.json()["needs_welcome"] is False

    assert client.patch("/api/v1/me", json={"adult": False}).status_code == 422
    assert client.patch("/api/v1/me", json={"timezone": "Mars/Olympus"}).status_code == 422
    assert client.patch("/api/v1/me", json={"first_name": "   "}).status_code == 422
    with SessionLocal() as db:
        assert db.scalars(select(User)).one().timezone == "Europe/Helsinki"
