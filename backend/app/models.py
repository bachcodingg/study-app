"""Every table, imported in one place so Alembic and tests see the whole schema."""

from app.accounts.models import LoginRequest, Session, User
from app.core.db import Base
from app.core.mail import Email
from app.courses.models import Course, Skill
from app.rehearsal.models import Criterion, Question

__all__ = [
    "Base",
    "Course",
    "Criterion",
    "Email",
    "LoginRequest",
    "Question",
    "Session",
    "Skill",
    "User",
]
