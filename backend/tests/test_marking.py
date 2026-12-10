"""Marking by model, with a fake provider: no request leaves the machine."""

import json
import uuid
from datetime import timedelta
from types import SimpleNamespace

import anthropic
import httpx2
import pytest
from rehearse import marker as phase0
from sqlalchemy import func, select

from app.core.db import SessionLocal, now
from app.llm import gateway
from app.llm.models import LlmCall
from app.rehearsal import importer, marking, worker
from app.rehearsal.content import ContentError, load_bank
from app.rehearsal.models import Attempt
from tests.test_attempts import page, start, upload

pytestmark = pytest.mark.usefixtures("question_bank")
HAIKU = phase0.MODELS["haiku"]


class FakeProvider:
    """Answers `messages.create` from a list of replies, and keeps every request."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.requests = []
        self.messages = self

    def create(self, **request):
        self.requests.append(request)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def reply(body, stop="end_turn", tokens=(6000, 900)):
    text = body if isinstance(body, str) else json.dumps(body)
    return SimpleNamespace(
        stop_reason=stop,
        content=[SimpleNamespace(type="text", text=text)],
        usage=SimpleNamespace(input_tokens=tokens[0], output_tokens=tokens[1]),
    )


def step(verdict, quote="", error="none"):
    return {"quote": quote, "reason": "Checked.", "verdict": verdict, "error": error}


GOOD = {
    "steps": {
        "a": step("yes", "f'(x) = 2x e^{3x} + 3x^2 e^{3x}"),
        "b": step("yes", "3e^{3x}"),
        "c": step("no", "", "missing"),
        "d": step("yes", "x = 0, x = -2/3"),
    },
    "final_answer": ["0", "-2/3"],
}


@pytest.fixture
def provider(monkeypatch):
    monkeypatch.setattr(marking, "enabled_model", lambda: HAIKU)
    fake = FakeProvider()
    gateway.use_client(fake)
    yield fake
    gateway.use_client(None)


def hand_in(client, pages=1):
    attempt = start(client)
    for _ in range(pages):
        upload(client, attempt["id"], page())
    r = client.post(f"/api/v1/attempts/{attempt['id']}/submit")
    return r, uuid.UUID(attempt["id"])


def test_the_model_marks_and_code_adds_up(signed_in, provider):
    provider.replies.append(reply(GOOD))
    r, attempt_id = hand_in(signed_in, pages=2)
    assert r.status_code == 202 and r.json()["status"] == "marking"
    assert r.json()["model_marks"] is True and r.json()["scheme"] is None

    assert worker.run_once() is True
    assert worker.run_once() is False  # nothing else waiting

    result = signed_in.get(f"/api/v1/attempts/{attempt_id}").json()
    assert result["status"] == "marked" and result["marker"] == "model"
    assert result["score"] == 4 and result["max_score"] == 5
    assert result["please_check"] is False
    c = result["marks"][2]
    assert (c["key"], c["verdict"], c["earned"], c["error_type"]) == ("c", "no", 0, "missing")
    assert result["marks"][0]["quote"].startswith("f'(x)")

    # The request is the Phase 0 one: same model, both pages, the fixed schema, no tools.
    [request] = provider.requests
    assert request["model"] == HAIKU.id and "tools" not in request
    images = [b for b in request["messages"][0]["content"] if b["type"] == "image"]
    assert len(images) == 2
    assert request["output_config"]["format"]["type"] == "json_schema"
    assert request["system"] == phase0.SYSTEM

    with SessionLocal() as db:
        call = db.scalars(select(LlmCall)).one()
        assert call.ok and call.kind == "mark_answer" and call.tokens_in == 6000
        assert call.cost_usd == pytest.approx(HAIKU.cost(6000, 900))
        attempt = db.get(Attempt, attempt_id)
        assert {m.prompt_version for m in attempt.marks} == {marking.PROMPT_VERSION}


def test_a_final_answer_that_code_disputes_says_please_check(signed_in, provider):
    claimed_right = json.loads(json.dumps(GOOD))
    claimed_right["final_answer"] = ["0", "2/3"]  # wrong, but the model said yes to step d
    provider.replies.append(reply(claimed_right))
    _, attempt_id = hand_in(signed_in)
    worker.run_once()
    result = signed_in.get(f"/api/v1/attempts/{attempt_id}").json()
    assert result["please_check"] is True and result["final_answer"] == ["0", "2/3"]


def test_two_failures_hand_it_to_the_student(signed_in, provider):
    provider.replies += [reply("not json"), reply(GOOD, stop="max_tokens")]
    _, attempt_id = hand_in(signed_in)
    worker.run_once()
    assert signed_in.get(f"/api/v1/attempts/{attempt_id}").json()["status"] == "marking"
    worker.run_once()
    result = signed_in.get(f"/api/v1/attempts/{attempt_id}").json()
    assert result["status"] == "self" and result["self_reason"] == "failed"
    assert result["scheme"] is not None  # so they can mark it themselves
    with SessionLocal() as db:
        assert db.get(Attempt, attempt_id).marking_tries == 2
        assert db.scalar(select(func.count()).select_from(LlmCall)) == 2


def test_a_refusal_or_a_lost_connection_is_a_failed_try(signed_in, provider):
    lost = anthropic.APIConnectionError(request=httpx2.Request("POST", "https://api.invalid"))
    provider.replies += [lost, reply(GOOD, stop="refusal")]
    _, attempt_id = hand_in(signed_in)
    worker.run_once()
    worker.run_once()
    assert signed_in.get(f"/api/v1/attempts/{attempt_id}").json()["self_reason"] == "failed"
    with SessionLocal() as db:
        calls = db.scalars(select(LlmCall).order_by(LlmCall.created_at)).all()
        assert [c.ok for c in calls] == [False, False]
        assert calls[0].error.startswith("APIConnectionError")


def test_no_photo_means_marking_it_yourself(signed_in, provider):
    attempt = start(signed_in)
    r = signed_in.post(f"/api/v1/attempts/{attempt['id']}/submit")
    assert r.json()["status"] == "self" and r.json()["self_reason"] == "no-photo"


def test_over_the_budget_nothing_is_sent(signed_in, provider):
    with SessionLocal() as db:  # this month, someone has spent the whole app's budget
        db.add(LlmCall(kind="mark_answer", model="x", cost_usd=1000.0, ok=True))
        db.commit()
    r, _ = hand_in(signed_in)
    assert r.json()["status"] == "self" and r.json()["self_reason"] == "budget"
    assert provider.requests == []


def test_last_months_spending_does_not_count(signed_in, provider):
    with SessionLocal() as db:
        db.add(
            LlmCall(
                kind="mark_answer",
                model="x",
                cost_usd=1000.0,
                created_at=now() - timedelta(days=40),
            )
        )
        db.commit()
    r, _ = hand_in(signed_in)
    assert r.json()["status"] == "marking"


def test_a_claim_left_by_a_crash_is_taken_over(signed_in, provider):
    provider.replies.append(reply(GOOD))
    _, attempt_id = hand_in(signed_in)
    with SessionLocal() as db:
        db.get(Attempt, attempt_id).claimed_at = now()  # another process is marking it
        db.commit()
    assert worker.run_once() is False
    with SessionLocal() as db:
        db.get(Attempt, attempt_id).claimed_at = now() - timedelta(minutes=6)  # it died
        db.commit()
    assert worker.run_once() is True
    assert signed_in.get(f"/api/v1/attempts/{attempt_id}").json()["status"] == "marked"


def test_a_step_with_marks_cannot_leave_the_bank(signed_in, provider, tmp_path):
    import shutil

    from app.core.settings import REPO_ROOT

    provider.replies.append(reply(GOOD))
    hand_in(signed_in)
    worker.run_once()
    for part in ("courses", "questions"):
        shutil.copytree(REPO_ROOT / part, tmp_path / part)
    path = tmp_path / "questions/calc-01.yaml"
    text = path.read_text(encoding="utf-8")
    start_c = text.index("  - id: c\n")
    path.write_text(
        text[:start_c] + text[text.index("  - id: d\n") :].replace("id: d", "id: c"),
        encoding="utf-8",
    )
    with SessionLocal() as db, pytest.raises(ContentError, match="already has marks"):
        importer.import_bank(db, load_bank(tmp_path))
