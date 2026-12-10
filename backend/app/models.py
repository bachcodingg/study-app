"""Every table, imported in one place so Alembic and tests see the whole schema."""

from app.accounts.models import LoginRequest, Session, User
from app.core.db import Base
from app.core.mail import Email
from app.courses.models import Course, Skill
from app.llm.models import LlmCall
from app.rehearsal.models import Attempt, Criterion, Mark, Photo, Question

__all__ = [
    "Attempt",
    "Base",
    "Course",
    "Criterion",
    "Email",
    "LlmCall",
    "LoginRequest",
    "Mark",
    "Photo",
    "Question",
    "Session",
    "Skill",
    "User",
]
