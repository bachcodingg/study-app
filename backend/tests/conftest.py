import os
import tempfile

# Settings are read at import: point them at a throwaway database before importing the app.
# CI sets DATABASE_URL to a PostgreSQL database instead.
_tmp = tempfile.mkdtemp(prefix="rehearse-test-")
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_tmp}/test.db")
os.environ["REHEARSE_MAIL"] = "memory"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core import mail  # noqa: E402
from app.core.db import engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402


@pytest.fixture(autouse=True)
def clean_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    mail.SENT.clear()
    yield
    mail.SENT.clear()


@pytest.fixture
def client():
    with TestClient(app, headers={"X-Requested-With": "rehearse"}) as c:
        yield c
