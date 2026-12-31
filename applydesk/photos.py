"""A photo question's answer (segment AD4E,
`applydesk/guide/segment_AD4E_photo_answer.md`).

The browser sends the original upload and the frame over it, in the
image's own pixels: its center, width and the photo's turn (`Frame`). This
module decodes the upload, applies its EXIF orientation, checks the frame
lies over the image, cuts out and turns what it shows, resizes it to the
question's kept size and re-encodes a metadata-free JPEG. Only that JPEG is
kept (`ApplicationPhoto`): the original never is.

A copy of Utilities' photo proof of concept (`utilityapps/photo_poc/
service.py`, segment U4), as Apply Desk copies RRW's ID alphabet: no package
imports another. Two things differ: the ratio is the question's, not a
fixed 4:5, and the kept size is the question's *Kept as*: *Photo*, 600 px on
the longer side, or *Document*, 1754 px, an A4 page at 150 dpi (author,
2026-12-08: "up to readable A4 page").

The services flush and never commit: the caller's transaction holds the
photo with the save it belongs to.
"""

from __future__ import annotations

import hashlib
import io
import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from PIL import Image, ImageCms, ImageOps, UnidentifiedImageError
from sqlalchemy import ColumnElement, func, select, update
from sqlalchemy.orm import Session

from applydesk import audit, clock
from applydesk.models import Application, ApplicationPhoto, Exercise, Person

KeptAs = Literal["photo", "document"]

#: The longer side kept, in pixels, for each *Kept as*.
LONGER_SIDE: dict[str, int] = {"photo": 600, "document": 1754}
#: The largest upload taken, for each *Kept as*: a phone's full-size
#: picture of a page often passes 5 MB.
MAX_UPLOAD_BYTES: dict[str, int] = {"photo": 5 * 1024 * 1024, "document": 10 * 1024 * 1024}
#: An A4 page, width : height, the ratio a *Document* question starts at.
A4 = (210, 297)
#: Decoded size refused beyond this, before the pixels are read: a
#: decompression bomb is a small file that decodes to a huge image.
MAX_PIXELS = 40_000_000
#: The most pixels the intermediate piece `_window` cuts may hold: a narrow
#: frame turned a quarter turn spans far more than the picture it lies over,
#: so a small upload could otherwise ask for gigabytes (Codex on #4438).
#: Twice the decoded limit leaves room for any frame over a picture inside it.
MAX_PIECE_PIXELS = 2 * MAX_PIXELS
#: Pillow reads a phone JPEG carrying more than one picture (a depth map or
#: HDR gain map, in an MPF segment) as "MPO"; its first frame is the photo.
ACCEPTED_FORMATS = frozenset({"JPEG", "MPO", "PNG", "WEBP"})
JPEG_QUALITY = 85
CONTENT_TYPE = "image/jpeg"
#: How far a frame's corner may fall outside the image: the browser's
#: rounding, not a margin anyone sees.
SLACK = 1.0
#: The largest turn, either way, in degrees.
MAX_ANGLE = 360.0
#: The longest file name kept (`ApplicationPhoto.file_name`).
MAX_NAME = 255

_DIGITS = re.compile(r"[0-9]{1,6}")


class PhotoRefused(ValueError):
    """An upload or a frame that is not kept; the message is the applicant's."""


def ratio_of(ratio_w: str, ratio_h: str) -> tuple[int, int] | None:
    """A question's ratio as two positive whole numbers, or None (ASCII
    digits only: "²" is a digit to `isdigit` but not to `int`)."""
    if not (_DIGITS.fullmatch(ratio_w) and _DIGITS.fullmatch(ratio_h)):
        return None
    w, h = int(ratio_w), int(ratio_h)
    return (w, h) if w > 0 and h > 0 else None


def kept_size(ratio_w: str, ratio_h: str, kept_as: str = "photo") -> tuple[int, int] | None:
    """The kept size for a ratio and a *Kept as*: the longer side
    `LONGER_SIDE`, the other by the ratio, rounded half up as the page's
    ``Math.round`` (4:5 as a photo is 480 x 600). None for a ratio that is
    not two positive whole numbers, or an unknown *Kept as*."""
    longer = LONGER_SIDE.get(kept_as)
    if longer is None or not (_DIGITS.fullmatch(ratio_w) and _DIGITS.fullmatch(ratio_h)):
        return None
    w, h = int(ratio_w), int(ratio_h)
    if w <= 0 or h <= 0:
        return None
    # Half up: Python's round() takes a half to the even side.
    if w >= h:
        size = longer, math.floor(longer * h / w + 0.5)
    else:
        size = math.floor(longer * w / h + 0.5), longer
    # A ratio so long its short side rounds to nothing keeps no picture
    # (Codex on #4438).
    return size if min(size) >= 1 else None


@dataclass(frozen=True)
class Frame:
    """The frame over the image, in the oriented image's pixels: its center,
    its width, the photo's turn on screen in degrees clockwise, and the
    question's ratio, width : height, which gives its height. At angle 0
    the frame is the axis-aligned rectangle centered on (cx, cy)."""

    cx: float
    cy: float
    width: float
    angle: float = 0.0
    ratio: tuple[int, int] = (4, 5)

    @property
    def height(self) -> float:
        across, down = self.ratio
        return self.width * down / across

    def corners(self) -> list[tuple[float, float]]:
        """The frame's corners in the image. The image is drawn turned
        clockwise by `angle`, so the frame lies turned the other way over
        it: a frame offset (dx, dy) is the image offset
        (dx cos a + dy sin a, -dx sin a + dy cos a), y pointing down."""
        a = math.radians(self.angle)
        cos, sin = math.cos(a), math.sin(a)
        w, h = self.width / 2, self.height / 2
        return [
            (self.cx + dx * cos + dy * sin, self.cy - dx * sin + dy * cos)
            for dx, dy in ((-w, -h), (w, -h), (w, h), (-w, h))
        ]


def _open(data: bytes, kept_as: str) -> Image.Image:
    if not data:
        raise PhotoRefused("The file is empty.")
    limit = MAX_UPLOAD_BYTES[kept_as]
    if len(data) > limit:
        raise PhotoRefused(f"The file is larger than {limit // (1024 * 1024)} MB.")
    try:
        image = Image.open(io.BytesIO(data))
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise PhotoRefused("The file cannot be read as a picture.") from exc
    if image.format not in ACCEPTED_FORMATS:
        raise PhotoRefused("Choose a JPEG, PNG or WebP picture.")
    if image.width * image.height > MAX_PIXELS:
        raise PhotoRefused("The picture has too many pixels to process.")
    try:
        image.load()
    except (OSError, ValueError, SyntaxError) as exc:
        raise PhotoRefused("The file cannot be read as a picture.") from exc
    return ImageOps.exif_transpose(image)


def _check(frame: Frame, size: tuple[int, int]) -> None:
    width, height = size
    values = (frame.cx, frame.cy, frame.width, frame.angle)
    if not all(math.isfinite(v) for v in values) or abs(frame.angle) > MAX_ANGLE:
        raise PhotoRefused("The crop is outside the picture.")
    # Both sides at least a pixel once rounded: a landscape ratio's height
    # can round to nothing, and an empty crop resizes to black (Codex on
    # #4438).
    if min(frame.ratio) <= 0 or round(frame.width) < 1 or round(frame.height) < 1:
        raise PhotoRefused("The crop is outside the picture.")
    for x, y in frame.corners():
        if not (-SLACK <= x <= width + SLACK and -SLACK <= y <= height + SLACK):
            raise PhotoRefused("The crop is outside the picture.")


def _flatten(image: Image.Image) -> Image.Image:
    """RGB, with any transparency on white."""
    if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.getchannel("A"))
        return background
    return image.convert("RGB")


# Pillow's stubs leave `createProfile`'s return partly untyped; wrapped,
# it is a typed profile.
_SRGB = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB"))  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]  -- partly untyped stub


def _to_srgb(image: Image.Image) -> Image.Image:
    """The pixels in sRGB when the upload carries a color profile (an
    iPhone's Display P3, say): the kept file carries none, so a browser
    reads it as sRGB. Without a profile, or one this cannot apply, the
    pixels are taken as sRGB already."""
    icc = image.info.get("icc_profile")
    if not isinstance(icc, bytes) or not icc or image.mode not in ("RGB", "RGBA", "CMYK"):
        return image
    try:
        source = ImageCms.ImageCmsProfile(io.BytesIO(icc))
        converted = ImageCms.profileToProfile(
            image, source, _SRGB, outputMode="RGBA" if image.mode == "RGBA" else "RGB"
        )
    except (ImageCms.PyCMSError, OSError, ValueError):
        return image
    return image if converted is None else converted


def _window(image: Image.Image, frame: Frame) -> Image.Image:
    """What the frame shows, at the image's own resolution: a piece cut out
    first, so a large image is never turned whole; that piece turned upright
    about the frame's center; then the frame cut from it. The piece covers
    both the frame's corners over the image and the upright frame about its
    center, since `rotate` keeps the canvas's size (U4's cold read)."""
    half_w, half_h = frame.width / 2, frame.height / 2
    xs, ys = zip(*frame.corners(), strict=True)
    left = math.floor(min(*xs, frame.cx - half_w)) - 2
    top = math.floor(min(*ys, frame.cy - half_h)) - 2
    right = math.ceil(max(*xs, frame.cx + half_w)) + 2
    bottom = math.ceil(max(*ys, frame.cy + half_h)) + 2
    if (right - left) * (bottom - top) > MAX_PIECE_PIXELS:
        raise PhotoRefused("The crop is too large to process.")
    piece = _flatten(_to_srgb(image.crop((left, top, right, bottom))))
    cx, cy = frame.cx - left, frame.cy - top
    if frame.angle % 360:
        # Pillow turns counterclockwise; the photo was turned clockwise.
        piece = piece.rotate(
            -frame.angle,
            resample=Image.Resampling.BICUBIC,
            center=(cx, cy),
            fillcolor=(255, 255, 255),
        )
    x0, y0 = round(cx - half_w), round(cy - half_h)
    return piece.crop((x0, y0, x0 + round(frame.width), y0 + round(frame.height)))


def fitted(size: tuple[int, int], ratio: tuple[int, int]) -> Frame:
    """The largest upright frame of ``ratio`` centered on an image of
    ``size``: what is kept when no frame was sent (a page without its
    script, segment AD4E rung 4)."""
    width, height = size
    across, down = ratio
    frame_width = min(float(width), height * across / down)
    return Frame(cx=width / 2, cy=height / 2, width=frame_width, ratio=ratio)


def process(
    data: bytes,
    frame: Frame | None,
    kept_as: str = "photo",
    ratio: tuple[int, int] | None = None,
) -> tuple[bytes, int, int]:
    """The kept JPEG for ``data`` as ``frame`` shows it, with its width and
    height, or `PhotoRefused`. With no frame, the largest centered one of
    ``ratio`` (`fitted`)."""
    if kept_as not in LONGER_SIDE:
        raise PhotoRefused("This question does not take a picture.")
    shape = frame.ratio if frame is not None else ratio
    if shape is None:
        raise PhotoRefused("This question's shape is not set.")
    size = kept_size(str(shape[0]), str(shape[1]), kept_as)
    if size is None:
        raise PhotoRefused("This question's shape is not set.")
    image = _open(data, kept_as)
    if frame is None:
        frame = fitted(image.size, shape)
    _check(frame, image.size)
    # Pillow types `size` with numpy's array type, which is not installed.
    out = _window(image, frame).resize(size, Image.Resampling.LANCZOS)  # pyright: ignore[reportUnknownMemberType]  -- numpy-typed overload
    # Pillow carries the upload's `info` (a comment, DPI, ...) through crop
    # and resize, and the JPEG encoder writes some of it by default.
    out.info.clear()
    buffer = io.BytesIO()
    # No `exif=` and no `icc_profile=`: the kept file carries no metadata.
    out.save(buffer, format="JPEG", quality=JPEG_QUALITY, optimize=True)
    return buffer.getvalue(), size[0], size[1]


def _clean_name(name: str) -> str:
    """The upload's name without any path, control characters, or length
    beyond `MAX_NAME`."""
    base = re.split(r"[\\/]", name)[-1]
    base = "".join(c for c in base if c.isprintable()).strip()
    return base[:MAX_NAME]


def held(session: Session, application: Application, key: str) -> ApplicationPhoto | None:
    """The application's photo for question ``key``, if it holds one: the
    row, whose picture is gone when ``deleted_at`` is set."""
    return session.scalar(
        select(ApplicationPhoto).where(
            ApplicationPhoto.application_id == application.id,
            ApplicationPhoto.question_key == key,
        )
    )


def keep(
    session: Session,
    exercise: Exercise,
    application: Application,
    key: str,
    data: bytes,
    frame: Frame | None,
    *,
    kept_as: str,
    file_name: str,
    actor: Person | None,
    ratio: tuple[int, int] | None = None,
) -> ApplicationPhoto:
    """Process ``data`` and keep it as the application's answer to question
    ``key``, replacing one it holds; audited. Refused (`PhotoRefused`) for a
    bad upload or frame, and for an application that is not a draft: a
    submitted one's photo is never replaced. Flushes."""
    if application.state != "draft":
        raise PhotoRefused("Only a draft's picture can be changed.")
    jpeg, width, height = process(data, frame, kept_as, ratio)
    photo = held(session, application, key)
    replaced = photo is not None and photo.deleted_at is None
    if photo is None:
        photo = ApplicationPhoto(application_id=application.id, question_key=key)
        session.add(photo)
    # A draft's replaced picture was never submitted: it is overwritten, not
    # kept (AD4E, Judgment calls).
    photo.file_name = _clean_name(file_name)
    photo.kept_as = kept_as
    photo.content_type = CONTENT_TYPE
    photo.width, photo.height = width, height
    photo.sha256 = hashlib.sha256(jpeg).hexdigest()
    photo.content, photo.deleted_at = jpeg, None
    session.flush()
    audit.write_event(
        session,
        event_type="application.photo_kept",
        actor=actor,
        exercise=exercise,
        refs={"application_id": application.id, "photo_id": photo.id},
        context={"question": key, "kept_as": kept_as, "replaced": replaced},
    )
    return photo


def remove(
    session: Session,
    exercise: Exercise,
    application: Application,
    key: str,
    *,
    actor: Person | None,
) -> bool:
    """Remove a draft's photo for question ``key``; whether one was held.
    Audited when one was. Refused for an application that is not a draft.
    Flushes."""
    if application.state != "draft":
        raise PhotoRefused("Only a draft's picture can be changed.")
    photo = held(session, application, key)
    if photo is None or photo.deleted_at is not None:  # a deleted one's record stays
        return False
    session.delete(photo)
    session.flush()
    audit.write_event(
        session,
        event_type="application.photo_removed",
        actor=actor,
        exercise=exercise,
        refs={"application_id": application.id},
        context={"question": key},
    )
    return True


@dataclass(frozen=True)
class Held:
    """A picture an application holds, as its page names it, or one it held
    until its exercise was archived or deleted (``deleted_at``; segment AD3, R9)."""

    file_name: str
    width: int
    height: int
    sha256: str = ""
    deleted_at: datetime | None = None

    def gone(self, zone: str, *, named: bool) -> str:
        """The words in a deleted picture's place. ``named`` gives the file's
        name, for its applicant alone: it could name a blind exercise's."""
        assert self.deleted_at is not None
        said = f"Picture deleted {clock.day_and_time(self.deleted_at, zone)}"
        size = f"{self.width} × {self.height}"
        return f"{said} ({self.file_name}, {size})" if named and self.file_name else said


def held_by(application_public_id: str) -> dict[str, Held]:
    """The pictures an application holds, by question key, read in a
    session of their own (the application page; segment AD4E)."""
    from applydesk import db  # the pages' sessions; the services take one

    session = db.new_session()
    try:
        rows = session.execute(
            select(
                ApplicationPhoto.question_key,
                ApplicationPhoto.file_name,
                ApplicationPhoto.width,
                ApplicationPhoto.height,
                ApplicationPhoto.sha256,
                ApplicationPhoto.deleted_at,
            )
            .join(Application, Application.id == ApplicationPhoto.application_id)
            .where(Application.public_id == application_public_id)
        ).all()
    finally:
        session.close()
    return {key: Held(name, w, h, sha, gone) for key, name, w, h, sha, gone in rows}


def tally(exercise_public_ids: Sequence[str]) -> dict[str, tuple[int, int]]:
    """How many pictures each exercise's applications hold and their bytes
    together, by its public ID, for the Lobby's archive and delete questions; one with
    none is left out."""
    from applydesk import db  # the pages' sessions; the services take one

    if not exercise_public_ids:
        return {}
    session = db.new_session()
    try:
        rows = session.execute(
            select(
                Exercise.public_id,
                func.count(ApplicationPhoto.id),
                func.sum(func.length(ApplicationPhoto.content)),
            )
            .join(Application, Application.exercise_id == Exercise.id)
            .join(ApplicationPhoto, ApplicationPhoto.application_id == Application.id)
            .where(
                Exercise.public_id.in_(exercise_public_ids), ApplicationPhoto.deleted_at.is_(None)
            )
            .group_by(Exercise.public_id)
        ).all()
    finally:
        session.close()
    return {public_id: (count, int(size or 0)) for public_id, count, size in rows}


def _of_exercises(exercise_ids: Sequence[int]) -> ColumnElement[bool]:
    owners = select(Application.id).where(Application.exercise_id.in_(exercise_ids))
    return ApplicationPhoto.application_id.in_(owners) & ApplicationPhoto.deleted_at.is_(None)


def count_in(session: Session, exercise_ids: Sequence[int]) -> int:
    """How many pictures the exercises' applications still hold."""
    counted = select(func.count(ApplicationPhoto.id)).where(_of_exercises(exercise_ids))
    return session.scalar(counted) or 0


def delete_in(session: Session, exercise: Exercise, at: datetime) -> int:
    """Delete every picture the exercise's applications hold, for good
    (ruling 85; segment AD3, R9), and say how many. Each one's row stays
    with its file name, size and ``deleted_at``. Only `exercises.archive`
    and `exercises.delete` call this, under the exercise's lock; they
    audit. Flushes."""
    held = list(session.scalars(select(ApplicationPhoto.id).where(_of_exercises([exercise.id]))))
    if held:
        session.execute(
            update(ApplicationPhoto)
            .where(ApplicationPhoto.id.in_(held))
            .values(content=None, deleted_at=at)
        )
    return len(held)


#: A question key as the image routes take it (``q<n>``); anything else is
#: no picture.
_KEY = re.compile(r"q[0-9]{1,8}")


@dataclass(frozen=True)
class Kept:
    """A kept picture's bytes, as an image route serves them."""

    content: bytes
    content_type: str
    sha256: str


def read(application_public_id: str, key: str) -> Kept | None:
    """The picture an application holds for question ``key``, read in a
    session of its own; None for none, or a key that is no question's.
    Who may read it is the route's (segment AD4E)."""
    if _KEY.fullmatch(key) is None:
        return None
    from applydesk import db  # the pages' sessions; the services take one

    session = db.new_session()
    try:
        row = session.scalar(
            select(ApplicationPhoto)
            .join(Application, Application.id == ApplicationPhoto.application_id)
            .where(
                Application.public_id == application_public_id,
                ApplicationPhoto.question_key == key,
            )
        )
        if row is None or row.content is None:  # none, or deleted
            return None
        return Kept(row.content, row.content_type, row.sha256)
    finally:
        session.close()
