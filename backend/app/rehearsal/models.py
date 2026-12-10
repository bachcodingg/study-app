"""Questions and their marking schemes; attempts at them, their photos and their marks.

A scheme is a list of criteria: yes/no steps worth 1 or 2 marks, each showing one skill.
Students only ever see verified questions. A question is never deleted, because attempts
and marks point at it; one that leaves the bank is retired.

A mark is never edited, so every estimate built on marks can be recomputed later.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, now

STATUSES = ("draft", "verified", "retired")
# open: being solved. marking: waiting for the model. self: the student marks it against the
# scheme (no model, or the model failed twice). marked: done.
ATTEMPT_STATUSES = ("open", "marking", "self", "marked")
VERDICTS = ("yes", "no", "unreadable")
MARKERS = ("model", "self")


class Question(Base):
    __tablename__ = "question"
    __table_args__ = (CheckConstraint(f"status IN {STATUSES}", name="status"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("course.id"), index=True)
    slug: Mapped[str] = mapped_column(String(40), unique=True)  # the file name, e.g. calc-01
    title: Mapped[str] = mapped_column(String(200))
    skill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("skill.id"))  # the main one
    body_md: Mapped[str] = mapped_column(Text)
    solution_md: Mapped[str] = mapped_column(Text)
    points: Mapped[int] = mapped_column(Integer)
    minutes: Mapped[int] = mapped_column(Integer)
    # The final answer for code to check: {"what": ..., "values": [...], "tolerance": ...}.
    answer: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    origin: Mapped[str] = mapped_column(String(20), default="written")  # by us, for the bank
    status: Mapped[str] = mapped_column(String(10), default="verified")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    criteria: Mapped[list[Criterion]] = relationship(
        back_populates="question",
        order_by="Criterion.position",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class Criterion(Base):
    """One step of the marking scheme."""

    __tablename__ = "criterion"
    __table_args__ = (UniqueConstraint("question_id", "key"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    question_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("question.id", ondelete="CASCADE"), index=True
    )
    key: Mapped[str] = mapped_column(String(2))  # a, b, c ... as in the file
    position: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    points: Mapped[int] = mapped_column(Integer)
    skill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("skill.id"))
    alternatives: Mapped[list[str]] = mapped_column(JSON, default=list)  # other ways to earn it
    # Needs the right value: an earlier error is not carried forward into this step.
    final: Mapped[bool] = mapped_column(Boolean, default=False)

    question: Mapped[Question] = relationship(back_populates="criteria")


class Attempt(Base):
    """One go at one question, by one student."""

    __tablename__ = "attempt"
    __table_args__ = (
        CheckConstraint(f"status IN {ATTEMPT_STATUSES}", name="status"),
        CheckConstraint(f"marker IN {MARKERS}", name="marker"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_account.id", ondelete="CASCADE"), index=True
    )
    question_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("question.id"), index=True)
    status: Mapped[str] = mapped_column(String(10), default="open")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    marked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # 0 = no help. The help ladder (week 7) raises it; helped answers count for less.
    help_level: Mapped[int] = mapped_column(Integer, default=0)
    # The student had seen this question's scheme before, in an earlier attempt.
    seen_before: Mapped[bool] = mapped_column(Boolean, default=False)
    marker: Mapped[str | None] = mapped_column(String(10))
    score: Mapped[int | None] = mapped_column(Integer)  # added up by code from the marks
    max_score: Mapped[int] = mapped_column(Integer)
    # Model marking: the final answer copied from the page, and whether code's check of it
    # disagrees with the model's verdict (then the result says "please check").
    final_answer: Mapped[list[str] | None] = mapped_column(JSON)
    please_check: Mapped[bool] = mapped_column(Boolean, default=False)
    # The worker's claim and its tries, so a crash mid-marking is picked up again.
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    marking_tries: Mapped[int] = mapped_column(Integer, default=0)
    marking_error: Mapped[str | None] = mapped_column(String(300))
    # Why the student marks it: off (no model marking), no-photo, failed or budget.
    self_reason: Mapped[str | None] = mapped_column(String(10))

    photos: Mapped[list[Photo]] = relationship(
        order_by="Photo.position", cascade="all, delete-orphan", lazy="selectin"
    )
    marks: Mapped[list[Mark]] = relationship(cascade="all, delete-orphan", lazy="selectin")


class Photo(Base):
    """A page of an answer: re-encoded JPEG, upright, no metadata. Deleted after 90 days."""

    __tablename__ = "photo"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    attempt_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("attempt.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer)
    jpeg: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)  # loaded when served
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    warnings: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)


class Mark(Base):
    """The verdict on one step of one attempt. Never edited."""

    __tablename__ = "mark"
    __table_args__ = (
        UniqueConstraint("attempt_id", "criterion_id"),
        CheckConstraint(f"verdict IN {VERDICTS}", name="verdict"),
        CheckConstraint(f"marker IN {MARKERS}", name="marker"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    attempt_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("attempt.id", ondelete="CASCADE"), index=True
    )
    criterion_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("criterion.id"), index=True)
    verdict: Mapped[str] = mapped_column(String(12))
    quote: Mapped[str] = mapped_column(Text, default="")  # the line of the page that decides it
    reason: Mapped[str] = mapped_column(Text, default="")
    error_type: Mapped[str | None] = mapped_column(String(20))
    marker: Mapped[str] = mapped_column(String(10))
    model: Mapped[str | None] = mapped_column(String(60))
    prompt_version: Mapped[str | None] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
