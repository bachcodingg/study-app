"""The background work: marking submitted answers, and deleting old photos.

One thread in the web process, which is enough for the pilot (one container). The queue is
the attempt table itself: an attempt waiting for marks has status "marking". A claim is a
conditional update, so two processes never mark the same answer, and a claim older than
`STALE` is taken over, so an answer is not lost if the process stops mid-marking.
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import timedelta

from sqlalchemy import or_, select, update

from app.core.db import SessionLocal, now
from app.llm import gateway
from app.rehearsal import attempts, marking
from app.rehearsal.models import Attempt

log = logging.getLogger("rehearse.worker")

MAX_TRIES = 2  # then the student marks it against the scheme
STALE = timedelta(minutes=5)
IDLE_SECONDS = 5.0
PURGE_EVERY = 3600.0

_wake = threading.Event()
_started = False
_lock = threading.Lock()


def wake() -> None:
    """Called after a submit, so marking starts at once instead of at the next poll."""
    _wake.set()


def _claimable():
    return or_(Attempt.claimed_at.is_(None), Attempt.claimed_at < now() - STALE)


def claim(db) -> Attempt | None:
    waiting = db.scalars(
        select(Attempt.id)
        .where(Attempt.status == "marking", _claimable())
        .order_by(Attempt.submitted_at)
        .limit(5)
    ).all()
    for attempt_id in waiting:
        taken = db.execute(
            update(Attempt)
            .where(Attempt.id == attempt_id, Attempt.status == "marking", _claimable())
            .values(claimed_at=now())
        ).rowcount
        db.commit()
        if taken == 1:
            return db.get(Attempt, attempt_id)
    return None


def run_once() -> bool:
    """Mark one waiting answer, if there is one. True if there was."""
    with SessionLocal() as db:
        attempt = claim(db)
        if attempt is None:
            return False
        attempt_id, tries = attempt.id, attempt.marking_tries + 1
        model = marking.enabled_model()
        try:
            if model is None:
                raise marking.MarkingFailed("marking by model was switched off")
            marking.mark_once(db, attempt, model)
            attempt.marking_tries = tries
            db.commit()
        except gateway.BudgetExceeded:
            db.rollback()
            _after_failure(db, attempt_id, tries, "over the monthly budget", give_up="budget")
        except (marking.MarkingFailed, gateway.CallFailed) as error:
            db.rollback()
            log.warning("marking %s failed: %s", attempt_id, error)
            give_up = "failed" if tries >= MAX_TRIES else None
            _after_failure(db, attempt_id, tries, str(error), give_up=give_up)
        return True


def _after_failure(db, attempt_id, tries: int, error: str, give_up: str | None) -> None:
    """Free the claim for another try, or hand the answer to the student to mark."""
    values = {"claimed_at": None, "marking_tries": tries, "marking_error": error[:300]}
    if give_up:
        values |= {"status": "self", "self_reason": give_up}
    db.execute(update(Attempt).where(Attempt.id == attempt_id).values(**values))
    db.commit()


def _loop() -> None:
    last_purge = 0.0
    while True:
        try:
            if time.monotonic() - last_purge > PURGE_EVERY:
                with SessionLocal() as db:
                    gone = attempts.purge_old_photos(db)
                if gone:
                    log.info("deleted %d old photos", gone)
                last_purge = time.monotonic()
            while run_once():
                pass
        except Exception:  # keep the thread alive; the next round tries again
            log.exception("background work failed")
        _wake.wait(IDLE_SECONDS)
        _wake.clear()


def start() -> None:
    global _started
    with _lock:
        if _started:
            return
        _started = True
    threading.Thread(target=_loop, name="rehearse-worker", daemon=True).start()
