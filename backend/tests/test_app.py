from fastapi.testclient import TestClient

from app.main import app


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"ok": True}
    assert r.headers["x-content-type-options"] == "nosniff"


def test_posts_without_the_header_are_refused():
    """A form on another site cannot add the header, so it cannot post with our cookie."""
    with TestClient(app) as bare:
        r = bare.post("/api/v1/anything")
    assert r.status_code == 403


def test_gets_need_no_header():
    with TestClient(app) as bare:
        assert bare.get("/api/health").status_code == 200
