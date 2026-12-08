import pytest
from PIL import Image, ImageDraw, ImageFilter

from rehearse.errors import RehearseError
from rehearse.photos import prepare, prepared_pages

IDS = ["A001", "A002"]


def page(size=(1500, 2000), colour="white"):
    image = Image.new("RGB", size, colour)
    draw = ImageDraw.Draw(image)
    for y in range(100, size[1] - 100, 60):
        draw.text((80, y), "f'(x) = 2x exp(3x) + 3x^2 exp(3x) = 0   " * 2, fill="black")
    return image


@pytest.fixture
def photos(tmp_path):
    folder = tmp_path / "photos"
    folder.mkdir()
    return folder


def test_prepares_pages_in_order(photos, tmp_path):
    page((3000, 4000)).save(photos / "A001.jpg")
    page().save(photos / "a001-2.PNG")
    intake = prepare(tmp_path, IDS)
    assert not intake.problems and not intake.warnings
    assert intake.missing == ["A002"]
    assert [p.name for p in prepared_pages(tmp_path)["A001"]] == ["A001-1.jpg", "A001-2.jpg"]
    with Image.open(tmp_path / "prepared/A001-1.jpg") as image:
        assert image.size == (1500, 2000)


def test_turns_the_photo_upright_and_drops_location(photos, tmp_path):
    exif = Image.Exif()
    exif[0x0112] = 6  # rotated
    exif.get_ifd(0x8825)[1] = "N"  # GPS
    page((2000, 1500)).save(photos / "A001.jpg", exif=exif)
    prepare(tmp_path, IDS)
    with Image.open(tmp_path / "prepared/A001-1.jpg") as image:
        assert image.size == (1500, 2000)
        assert not image.getexif() and "exif" not in image.info


def test_warns_about_poor_photos(photos, tmp_path):
    page().filter(ImageFilter.GaussianBlur(8)).save(photos / "A001.jpg")
    page((600, 800), colour="#333").save(photos / "A002.jpg")
    warnings = " ".join(prepare(tmp_path, IDS).warnings)
    assert "A001.jpg: may be blurred" in warnings
    assert "A002.jpg: small" in warnings and "A002.jpg: dark" in warnings


def test_reports_files_it_cannot_use(photos, tmp_path):
    page().save(photos / "A001.jpg")
    page().save(photos / "A001-1.jpg")
    page().save(photos / "A999.jpg")
    (photos / "A002.jpg").write_bytes(b"not an image")
    (photos / "notes.txt").write_text("hello")
    intake = prepare(tmp_path, IDS)
    assert len(intake.problems) == 4
    assert list(intake.pages) == ["A001"]


def test_an_answer_with_an_unreadable_page_is_left_out(photos, tmp_path):
    page().save(photos / "A001.jpg")
    (photos / "A001-2.jpg").write_bytes(b"broken")
    assert prepare(tmp_path, IDS).missing == IDS
    with pytest.raises(RehearseError):
        prepared_pages(tmp_path)
