"""Questions and their marking schemes.

A scheme is a list of criteria: yes/no steps worth 1 or 2 marks, each showing one skill.
Students only ever see verified questions. A question is never deleted, because attempts
and marks will point at it; one that leaves the bank is retired.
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
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, now

STATUSES = ("draft", "verified", "retired")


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
