import os
import tempfile

# Settings are read at import: point them at a throwaway database before importing the app.
# CI sets DATABASE_URL to a PostgreSQL database instead.
_tmp = tempfile.mkdtemp(prefix="rehearse-test-")
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_tmp}/test.db")
os.environ["REHEARSE_MAIL"] = "memory"
os.environ["REHEARSE_WORKER"] = "off"  # tests run the worker by hand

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


def sign_in(client, email="ada@example.org"):
    """Give a client a session, the way a person gets one: by the emailed code."""
    import re

    from app.accounts import service

    service._by_ip.clear()
    r = client.post("/api/v1/auth/link", json={"email": email})
    code = re.search(r"code: (\d{3} \d{3})", mail.SENT[-1]["body"]).group(1)
    verify = {"request_id": r.json()["request_id"], "code": code}
    assert client.post("/api/v1/auth/verify", json=verify).status_code == 200
    return client


@pytest.fixture
def signed_in(client):
    return sign_in(client)


@pytest.fixture
def other_student():
    """A second student, in a client of their own."""
    with TestClient(app, headers={"X-Requested-With": "rehearse"}) as c:
        yield sign_in(c, "grace@example.org")


@pytest.fixture
def question_bank():
    """The repository's questions, imported."""
    from app.core.db import SessionLocal
    from app.core.settings import REPO_ROOT
    from app.rehearsal import importer
    from app.rehearsal.content import load_bank

    with SessionLocal() as db:
        importer.import_bank(db, load_bank(REPO_ROOT))
