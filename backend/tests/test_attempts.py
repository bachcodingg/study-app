"""Attempts: start, photograph, hand in, mark it yourself. Nobody else sees them."""

import io
from datetime import timedelta

import pytest
from PIL import Image, ImageDraw
from sqlalchemy import select

from app.core.db import SessionLocal, now
from app.rehearsal import attempts
from app.rehearsal.models import Attempt, Photo

pytestmark = pytest.mark.usefixtures("question_bank")


def page(size=(1600, 1200), colour="white", orientation=None) -> bytes:
    """A photographed page: lines of 'writing', optionally with camera metadata."""
    image = Image.new("RGB", size, colour)
    draw = ImageDraw.Draw(image)
    for y in range(80, size[1] - 80, 40):
        draw.line((80, y, size[0] - 80, y + 6), fill="black", width=3)
    out = io.BytesIO()
    exif = Image.Exif()
    exif[0x010F] = "PhoneMaker"  # camera make
    if orientation:
        exif[0x0112] = orientation
    image.save(out, "JPEG", exif=exif.tobytes())
    return out.getvalue()


def start(client, slug="calc-01"):
    r = client.post("/api/v1/attempts", json={"question": slug})
    assert r.status_code == 200, r.text
    return r.json()


def upload(client, attempt_id, data=None, content_type="image/jpeg"):
    return client.post(
        f"/api/v1/attempts/{attempt_id}/photos",
        content=data if data is not None else page(),
        headers={"Content-Type": content_type},
    )


def test_starting_twice_gives_the_same_open_attempt(signed_in):
    first = start(signed_in)
    assert first["status"] == "open"
    assert first["scheme"] is None and first["marks"] is None  # nothing to copy from
    assert first["max_score"] == 5 and first["seen_before"] is False
    assert start(signed_in)["id"] == first["id"]
    listed = signed_in.get("/api/v1/questions/calc-01").json()["attempts"]
    assert [a["id"] for a in listed] == [first["id"]]


def test_a_photo_is_upright_and_carries_no_metadata(signed_in):
    attempt = start(signed_in)
    r = upload(signed_in, attempt["id"], page(orientation=6))  # taken with the phone turned
    assert r.status_code == 200, r.text
    [photo] = r.json()["photos"]
    assert photo["warnings"] == []

    r = signed_in.get(f"/api/v1/attempts/{attempt['id']}/photos/{photo['id']}")
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    assert "private" in r.headers["cache-control"]
    assert b"PhoneMaker" not in r.content
    with Image.open(io.BytesIO(r.content)) as stored:
        assert stored.width < stored.height  # turned upright
        assert max(stored.size) <= 2000
        assert not stored.getexif()


def test_a_poor_photo_gets_warnings(signed_in):
    attempt = start(signed_in)
    dark = io.BytesIO()
    Image.new("RGB", (1200, 900), (30, 30, 30)).save(dark, "JPEG")
    warnings = upload(signed_in, attempt["id"], dark.getvalue()).json()["photos"][0]["warnings"]
    assert any("dark" in w for w in warnings) and any("blurred" in w for w in warnings)


def test_photos_that_are_refused(signed_in):
    attempt = start(signed_in)
    r = upload(signed_in, attempt["id"], b"not an image", "image/jpeg")
    assert r.status_code == 422 and "not a photo that can be read" in r.json()["detail"]
    gif = io.BytesIO()
    Image.new("RGB", (10, 10)).save(gif, "GIF")
    assert upload(signed_in, attempt["id"], gif.getvalue()).status_code == 422
    huge = b"\xff" * (15 * 1024 * 1024 + 1)
    assert upload(signed_in, attempt["id"], huge).status_code == 413
    for _ in range(attempts.MAX_PHOTOS):
        assert upload(signed_in, attempt["id"]).status_code == 200
    r = upload(signed_in, attempt["id"])
    assert r.status_code == 409 and "at most 4 pages" in r.json()["detail"]


def test_a_photo_can_be_taken_again(signed_in):
    attempt = start(signed_in)
    photo = upload(signed_in, attempt["id"]).json()["photos"][0]
    r = signed_in.delete(f"/api/v1/attempts/{attempt['id']}/photos/{photo['id']}")
    assert r.status_code == 200 and r.json()["photos"] == []
    assert (
        signed_in.get(f"/api/v1/attempts/{attempt['id']}/photos/{photo['id']}").status_code == 404
    )


def test_without_a_model_you_mark_it_yourself(signed_in):
    attempt = start(signed_in)
    upload(signed_in, attempt["id"])
    r = signed_in.post(f"/api/v1/attempts/{attempt['id']}/submit")
    assert r.status_code == 200
    handed_in = r.json()
    assert handed_in["status"] == "self" and handed_in["self_reason"] == "off"
    assert handed_in["model_marks"] is False
    assert [c["key"] for c in handed_in["scheme"]["criteria"]] == ["a", "b", "c", "d"]
    assert handed_in["scheme"]["solution_md"]
    # Photos are final once handed in.
    assert upload(signed_in, attempt["id"]).status_code == 409

    verdicts = {"a": "yes", "b": "yes", "c": "no", "d": "yes"}
    r = signed_in.post(f"/api/v1/attempts/{attempt['id']}/self-marks", json={"verdicts": verdicts})
    assert r.status_code == 200, r.text
    marked = r.json()
    assert marked["status"] == "marked" and marked["marker"] == "self"
    assert marked["score"] == 4  # a 1 + b 1 + d 2, added up by code
    assert [(m["key"], m["earned"]) for m in marked["marks"]] == [
        ("a", 1),
        ("b", 1),
        ("c", 0),
        ("d", 2),
    ]
    again = signed_in.post(
        f"/api/v1/attempts/{attempt['id']}/self-marks", json={"verdicts": verdicts}
    )
    assert again.status_code == 409  # marks are never changed

    # The next attempt at the same question knows the scheme has been seen.
    assert start(signed_in)["seen_before"] is True


def test_self_marks_need_every_step_yes_or_no(signed_in):
    attempt = start(signed_in)
    signed_in.post(f"/api/v1/attempts/{attempt['id']}/submit", json={"mark_myself": True})
    url = f"/api/v1/attempts/{attempt['id']}/self-marks"
    assert signed_in.post(url, json={"verdicts": {"a": "yes"}}).status_code == 422
    unreadable = {"a": "yes", "b": "yes", "c": "unreadable", "d": "no"}
    assert signed_in.post(url, json={"verdicts": unreadable}).status_code == 422
    extra = {"a": "yes", "b": "yes", "c": "no", "d": "no", "e": "yes"}
    assert signed_in.post(url, json={"verdicts": extra}).status_code == 422


def test_choosing_to_mark_it_yourself(signed_in):
    attempt = start(signed_in)
    r = signed_in.post(f"/api/v1/attempts/{attempt['id']}/submit", json={"mark_myself": True})
    assert r.json()["status"] == "self" and r.json()["self_reason"] is None
    r = signed_in.post(f"/api/v1/attempts/{attempt['id']}/submit")
    assert r.status_code == 409


def test_nobody_else_sees_or_changes_an_attempt(signed_in, other_student):
    attempt = start(signed_in)
    photo = upload(signed_in, attempt["id"]).json()["photos"][0]
    base = f"/api/v1/attempts/{attempt['id']}"
    tries = [
        other_student.get(base),
        other_student.get(f"{base}/photos/{photo['id']}"),
        other_student.delete(f"{base}/photos/{photo['id']}"),
        other_student.post(
            f"{base}/photos", content=page(), headers={"Content-Type": "image/jpeg"}
        ),
        other_student.post(f"{base}/submit"),
        other_student.post(f"{base}/self-marks", json={"verdicts": {"a": "yes"}}),
    ]
    assert [r.status_code for r in tries] == [404] * len(tries)
    assert other_student.get("/api/v1/questions/calc-01").json()["attempts"] == []
    assert signed_in.get(base).json()["status"] == "open"  # untouched


def test_a_photo_of_another_attempt_is_not_served(signed_in):
    one, two = start(signed_in, "calc-01"), start(signed_in, "calc-02")
    photo = upload(signed_in, one["id"]).json()["photos"][0]
    assert signed_in.get(f"/api/v1/attempts/{two['id']}/photos/{photo['id']}").status_code == 404


def test_signed_out_gets_nothing(client):
    assert client.post("/api/v1/attempts", json={"question": "calc-01"}).status_code == 401


def test_only_verified_questions_can_be_started(signed_in):
    r = signed_in.post("/api/v1/attempts", json={"question": "nope-01"})
    assert r.status_code == 404


def test_old_photos_are_deleted_and_the_marks_stay(signed_in):
    attempt = start(signed_in)
    upload(signed_in, attempt["id"])
    upload(signed_in, attempt["id"])
    with SessionLocal() as db:
        first = db.scalars(select(Photo).order_by(Photo.position)).first()
        first.created_at = now() - timedelta(days=91)
        db.commit()
        assert attempts.purge_old_photos(db) == 1
        assert len(db.get(Attempt, first.attempt_id).photos) == 1
