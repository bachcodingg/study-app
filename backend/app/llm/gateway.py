"""The one place that talks to the model provider.

Every request is checked against two monthly caps first, one per student and one for the
whole app, using its worst-case cost. Every request is recorded, whether it worked or not.
The SDK retries rate limits and server errors itself (twice); callers decide what to do
with an answer that is cut off or refused.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import anthropic
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

from app.core.db import now
from app.core.settings import settings
from app.llm.models import LlmCall


@dataclass(frozen=True)
class Price:
    model: str
    input_per_million: float  # dollars
    output_per_million: float

    def cost(self, tokens_in: int, tokens_out: int) -> float:
        return (tokens_in * self.input_per_million + tokens_out * self.output_per_million) / 1e6


class BudgetExceeded(Exception):
    """This month's cap would be passed. Nothing was sent."""


class CallFailed(Exception):
    """The provider could not be reached or answered with an error, after the SDK's retries."""


_client: Any = None


def client() -> Any:
    global _client
    if _client is None:
        # Reads ANTHROPIC_API_KEY. A marking request can take a minute; never wait forever.
        _client = anthropic.Anthropic(max_retries=2, timeout=180.0)
    return _client


def use_client(fake: Any) -> None:
    """Tests replace the provider with an object that has `messages.create`."""
    global _client
    _client = fake


def _month_start() -> datetime:
    t = now()
    return datetime(t.year, t.month, 1, tzinfo=UTC)


def spent_this_month(db: DbSession, user_id: uuid.UUID | None = None) -> float:
    query = select(func.coalesce(func.sum(LlmCall.cost_usd), 0.0)).where(
        LlmCall.created_at >= _month_start()
    )
    if user_id is not None:
        query = query.where(LlmCall.user_id == user_id)
    return float(db.scalar(query))


def can_spend(db: DbSession, user_id: uuid.UUID, worst_cost: float) -> bool:
    mine = spent_this_month(db, user_id) + worst_cost <= settings.ai_budget_user_usd
    return mine and spent_this_month(db) + worst_cost <= settings.ai_budget_total_usd


def create(
    db: DbSession,
    *,
    user_id: uuid.UUID,
    kind: str,
    price: Price,
    request: dict[str, Any],
    worst_cost: float,
) -> Any:
    """Send one Messages request and record it. Returns the message, whatever its stop reason."""
    if not can_spend(db, user_id, worst_cost):
        raise BudgetExceeded(kind)
    record = LlmCall(user_id=user_id, kind=kind, model=price.model)
    started = time.monotonic()
    try:
        message = client().messages.create(**request)
    except anthropic.APIError as error:
        record.latency_ms = int((time.monotonic() - started) * 1000)
        record.error = f"{type(error).__name__}: {error}"[:300]
        db.add(record)
        db.commit()
        raise CallFailed(record.error) from error

    record.latency_ms = int((time.monotonic() - started) * 1000)
    record.tokens_in = message.usage.input_tokens
    record.tokens_out = message.usage.output_tokens
    record.cost_usd = price.cost(record.tokens_in, record.tokens_out)
    record.ok = message.stop_reason == "end_turn"
    record.error = None if record.ok else f"stop_reason: {message.stop_reason}"
    db.add(record)
    db.commit()
    return message
