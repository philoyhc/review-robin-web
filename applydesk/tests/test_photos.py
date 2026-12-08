"""A photo question's answer (segment AD4E rung 2, `applydesk/photos.py`):
the kept size by *Kept as* and ratio, the refusals, a metadata-free JPEG
of exactly what the frame shows, and a draft's photo kept, replaced and
removed in one row, audited."""

from __future__ import annotations

import io
from collections.abc import Iterator

import pytest
from PIL import Image
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from applydesk import db, photos, submissions
from applydesk.models import ApplicationPhoto, AuditEvent
from applydesk.photos import Frame, PhotoRefused
from applydesk.tests.test_submissions import _applicant, _exercise
from applydesk.tests.test_submissions import open_form as open_form  # the fixture

pytestmark = pytest.mark.usefixtures("applydesk_db")


@pytest.fixture
def session() -> Iterator[Session]:
    s = db.new_session()
    yield s
    s.close()


def _picture(size: tuple[int, int] = (800, 1000), fmt: str = "JPEG", exif: bool = False) -> bytes:
    image = Image.new("RGB", size, (200, 30, 30))
    # A blue right half, so the crop's place shows in the result.
    image.paste((30, 30, 200), (size[0] // 2, 0, size[0], size[1]))
    buffer = io.BytesIO()
    if exif:
        tags = Image.Exif()
        tags[0x010F] = "Phone maker"  # Make
        image.save(buffer, format=fmt, exif=tags)
    else:
        image.save(buffer, format=fmt)
    return buffer.getvalue()


@pytest.mark.parametrize(
    ("ratio", "kept_as", "expected"),
    [
        (("4", "5"), "photo", (480, 600)),
        (("1", "1"), "photo", (600, 600)),
        (("16", "7"), "photo", (600, 263)),
        (("210", "297"), "document", (1240, 1754)),
        (("297", "210"), "document", (1754, 1240)),
    ],
)
def test_the_kept_size_follows_the_ratio_and_kept_as(
    ratio: tuple[str, str], kept_as: str, expected: tuple[int, int]
) -> None:
    assert photos.kept_size(*ratio, kept_as) == expected


@pytest.mark.parametrize(
    ("ratio", "kept_as"),
    [
        (("0", "5"), "photo"),
        (("", "5"), "photo"),
        (("4", "x"), "photo"),
        (("4", "5"), "scan"),
        (("9999", "1"), "photo"),  # its short side rounds to nothing (Codex on #4438)
    ],
)
def test_an_unset_ratio_or_unknown_kind_has_no_size(ratio: tuple[str, str], kept_as: str) -> None:
    assert photos.kept_size(*ratio, kept_as) is None


def test_a_photo_is_kept_at_its_size_with_no_metadata() -> None:
    jpeg, width, height = photos.process(
        _picture(exif=True), Frame(cx=400, cy=500, width=800), "photo"
    )
    kept = Image.open(io.BytesIO(jpeg))
    assert (kept.format, kept.size, (width, height)) == ("JPEG", (480, 600), (480, 600))
    assert not kept.getexif() and "icc_profile" not in kept.info


def test_a_document_is_kept_large_enough_to_read_an_a4_page() -> None:
    frame = Frame(cx=1050, cy=1485, width=2100, ratio=photos.A4)
    jpeg, width, height = photos.process(_picture((2100, 2970)), frame, "document")
    assert (width, height) == (1240, 1754)
    assert Image.open(io.BytesIO(jpeg)).size == (1240, 1754)


def test_the_frame_decides_what_is_kept() -> None:
    # The left half only: red, no blue.
    jpeg, *_ = photos.process(_picture(), Frame(cx=200, cy=500, width=400, ratio=(2, 5)), "photo")
    r, _, b = Image.open(io.BytesIO(jpeg)).convert("RGB").getpixel((100, 300))  # pyright: ignore[reportGeneralTypeIssues, reportAssignmentType]  -- an RGB pixel
    assert r > 150 and b < 100


@pytest.mark.parametrize(
    ("data", "frame", "kept_as", "said"),
    [
        (b"", Frame(cx=400, cy=500, width=800), "photo", "empty"),
        (b"not a picture", Frame(cx=400, cy=500, width=800), "photo", "cannot be read"),
        (_picture(fmt="GIF"), Frame(cx=400, cy=500, width=800), "photo", "JPEG, PNG or WebP"),
        (_picture(), Frame(cx=600, cy=500, width=800), "photo", "outside"),
        (_picture(), Frame(cx=400, cy=500, width=800, angle=45), "photo", "outside"),
        (_picture(), Frame(cx=400, cy=500, width=float("nan")), "photo", "outside"),
        (_picture(), Frame(cx=400, cy=500, width=800, ratio=(0, 5)), "photo", "shape"),
        # A landscape frame a pixel wide is no height at all (Codex on #4438).
        (_picture(), Frame(cx=50, cy=50, width=1, ratio=(3, 1)), "photo", "outside"),
        (_picture(), Frame(cx=400, cy=500, width=800, ratio=(9999, 1)), "photo", "shape"),
        (_picture(), Frame(cx=400, cy=500, width=800), "scan", "does not take"),
    ],
)
def test_a_bad_upload_or_frame_is_refused_with_its_reason(
    data: bytes, frame: Frame, kept_as: str, said: str
) -> None:
    with pytest.raises(PhotoRefused, match=said):
        photos.process(data, frame, kept_as)


def test_each_kind_has_its_own_upload_limit() -> None:
    big = b"\xff" * (6 * 1024 * 1024)
    with pytest.raises(PhotoRefused, match="larger than 5 MB"):
        photos.process(big, Frame(cx=1, cy=1, width=1), "photo")
    # Six MB passes a document's limit, and fails as not a picture instead.
    with pytest.raises(PhotoRefused, match="cannot be read"):
        photos.process(big, Frame(cx=1, cy=1, width=1), "document")


def test_a_narrow_frame_turned_a_quarter_is_refused_before_cutting() -> None:
    """Codex on #4438: a 100 x 40000 picture under a 1000:1 frame turned 90
    degrees asks for a 40004 x 40005 piece; refused before it is allocated."""
    tall = io.BytesIO()
    Image.new("RGB", (100, 40000), (10, 10, 10)).save(tall, format="PNG")
    frame = Frame(cx=50, cy=20000, width=40000, angle=90, ratio=(1000, 1))
    with pytest.raises(PhotoRefused, match="too large to process"):
        photos.process(tall.getvalue(), frame, "photo")


def test_too_many_pixels_is_refused_before_decoding(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(photos, "MAX_PIXELS", 100)
    with pytest.raises(PhotoRefused, match="too many pixels"):
        photos.process(_picture(), Frame(cx=400, cy=500, width=800), "photo")


def _rows(session: Session, application_id: int) -> int:
    return (
        session.scalar(
            select(func.count())
            .select_from(ApplicationPhoto)
            .where(ApplicationPhoto.application_id == application_id)
        )
        or 0
    )


def _events(session: Session, event_type: str) -> int:
    return (
        session.scalar(
            select(func.count()).select_from(AuditEvent).where(AuditEvent.event_type == event_type)
        )
        or 0
    )


def test_a_drafts_photo_is_kept_replaced_and_removed(session: Session, open_form: str) -> None:
    exercise = _exercise(session, open_form)
    person = _applicant(session)
    draft = submissions.start(session, exercise, person)
    frame = Frame(cx=400, cy=500, width=800)
    first = photos.keep(
        session, exercise, draft, "q9", _picture(), frame,
        kept_as="photo", file_name="C:\\Users\\me\\face.jpg", actor=person,
    )  # fmt: skip
    assert first.file_name == "face.jpg" and (first.width, first.height) == (480, 600)
    old = first.sha256
    again = photos.keep(
        session, exercise, draft, "q9", _picture((1000, 1000)), Frame(cx=500, cy=500, width=400),
        kept_as="photo", file_name="other.png", actor=person,
    )  # fmt: skip
    session.commit()
    # Replaced in place: one row, the new picture's bytes.
    assert again.id == first.id and _rows(session, draft.id) == 1
    assert again.sha256 != old and again.file_name == "other.png"
    assert _events(session, "application.photo_kept") == 2
    assert photos.remove(session, exercise, draft, "q9", actor=person)
    assert not photos.remove(session, exercise, draft, "q9", actor=person)
    session.commit()
    assert _rows(session, draft.id) == 0 and _events(session, "application.photo_removed") == 1


def test_a_refused_picture_keeps_the_one_held(session: Session, open_form: str) -> None:
    exercise = _exercise(session, open_form)
    person = _applicant(session)
    draft = submissions.start(session, exercise, person)
    kept = photos.keep(
        session, exercise, draft, "q9", _picture(), Frame(cx=400, cy=500, width=800),
        kept_as="photo", file_name="face.jpg", actor=person,
    )  # fmt: skip
    sha = kept.sha256
    with pytest.raises(PhotoRefused):
        photos.keep(
            session, exercise, draft, "q9", b"junk", Frame(cx=1, cy=1, width=1),
            kept_as="photo", file_name="bad.jpg", actor=person,
        )  # fmt: skip
    held = photos.held(session, draft, "q9")
    assert held is not None and held.sha256 == sha


def test_a_submitted_applications_photo_cannot_change(session: Session, open_form: str) -> None:
    exercise = _exercise(session, open_form)
    person = _applicant(session)
    draft = submissions.start(session, exercise, person)
    draft.state = "submitted"
    with pytest.raises(PhotoRefused, match="Only a draft"):
        photos.keep(
            session, exercise, draft, "q9", _picture(), Frame(cx=400, cy=500, width=800),
            kept_as="photo", file_name="face.jpg", actor=person,
        )  # fmt: skip
    with pytest.raises(PhotoRefused, match="Only a draft"):
        photos.remove(session, exercise, draft, "q9", actor=person)
