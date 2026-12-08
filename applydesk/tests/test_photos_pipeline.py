"""Utilities' U4 pipeline tests, ported with the pipeline (segment AD4E,
the cumulative read): Apply Desk's `photos` is a copy of U4's, so the
steps where a slip keeps the wrong part of a picture are held here too:
EXIF orientation, a turned frame, transparency on white, a phone's MPO,
a colour profile to sRGB, and the window cut at its own size."""

from __future__ import annotations

import io

import pytest
from PIL import Image, ImageChops, ImageCms, ImageStat

from applydesk import photos
from applydesk.photos import Frame


def _process(data: bytes, frame: Frame) -> bytes:
    """U4's `process`: the kept JPEG for a 4:5 photo question."""
    return photos.process(data, frame, "photo")[0]


def _image_bytes(
    size: tuple[int, int] = (800, 1000),
    fmt: str = "JPEG",
    mode: str = "RGB",
    color: object = (200, 30, 60),
    exif: Image.Exif | None = None,
) -> bytes:
    buffer = io.BytesIO()
    image = Image.new(mode, size, color)  # pyright: ignore[reportArgumentType]  -- a test helper's loose color
    options = {"exif": exif} if exif is not None else {}
    image.save(buffer, format=fmt, **options)
    return buffer.getvalue()


FULL = Frame(400, 500, 800)


def _open(data: bytes) -> Image.Image:
    return Image.open(io.BytesIO(data))


def test_png_and_webp_are_accepted_and_transparency_lands_on_white() -> None:
    png = _image_bytes(fmt="PNG", mode="RGBA", color=(0, 0, 0, 0))
    out = _open(_process(png, FULL)).convert("RGB")
    assert out.getpixel((10, 10)) == (255, 255, 255)
    webp = _image_bytes(fmt="WEBP")
    assert _open(_process(webp, FULL)).size == (480, 600)


def test_a_rotated_phone_photo_is_cropped_upright() -> None:
    """Stored 1000 wide by 800 high with orientation 6 (turn 90° clockwise
    to view), it is seen 800 wide by 1000 high, the stored top half on the
    seen right. The browser's rectangle is in the seen pixels."""
    stored = Image.new("RGB", (1000, 800), (0, 0, 255))
    stored.paste((255, 0, 0), (0, 0, 1000, 400))  # stored top half red
    exif = Image.Exif()
    exif[0x0112] = 6
    buffer = io.BytesIO()
    stored.save(buffer, format="JPEG", exif=exif)
    data = buffer.getvalue()

    def centre(frame: Frame) -> tuple[int, ...]:
        pixel = _open(_process(data, frame)).convert("RGB").getpixel((240, 300))
        assert isinstance(pixel, tuple)
        return pixel

    assert centre(Frame(600, 250, 400))[0] > 200  # seen right: red
    assert centre(Frame(200, 250, 400))[2] > 200  # seen left: blue


def _halves() -> bytes:
    """1000 by 1000, its left half red and its right half blue."""
    image = Image.new("RGB", (1000, 1000), (0, 0, 255))
    image.paste((255, 0, 0), (0, 0, 500, 1000))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _rgb(image: Image.Image, x: int, y: int) -> tuple[int, int, int]:
    pixel = image.convert("RGB").getpixel((x, y))
    assert isinstance(pixel, tuple)
    return pixel[0], pixel[1], pixel[2]


def test_a_photo_turned_a_quarter_clockwise_saves_as_seen() -> None:
    """Turned 90° clockwise on screen, the photo's left side is at the
    window's top: red above, blue below."""
    out = _open(_process(_halves(), Frame(500, 500, 400, angle=90)))
    assert out.size == (480, 600)
    assert _rgb(out, 240, 60)[0] > 200 and _rgb(out, 240, 540)[2] > 200
    turned_back = _open(_process(_halves(), Frame(500, 500, 400, angle=-90)))
    assert _rgb(turned_back, 240, 60)[2] > 200 and _rgb(turned_back, 240, 540)[0] > 200


def test_a_slightly_turned_photo_keeps_the_window_filled() -> None:
    """A small turn, the window well inside: no fill color reaches the
    saved photo's corners."""
    out = _open(_process(_halves(), Frame(500, 500, 400, angle=15)))
    for x, y in ((2, 2), (477, 2), (2, 597), (477, 597)):
        assert _rgb(out, x, y) != (255, 255, 255)


def test_a_jpeg_comment_is_not_carried_into_the_saved_photo() -> None:
    """Codex on #3824: Pillow carries `info` through crop and resize, and
    the JPEG encoder writes an inherited `comment` unless told otherwise."""
    buffer = io.BytesIO()
    Image.new("RGB", (800, 1000), (10, 20, 30)).save(buffer, format="JPEG", comment=b"note")
    saved = _open(_process(buffer.getvalue(), FULL))
    assert "comment" not in saved.info
    assert b"note" not in _process(buffer.getvalue(), FULL)


def test_a_color_key_transparent_png_lands_on_white() -> None:
    """Codex on #3824: an RGB PNG whose tRNS chunk marks one color
    transparent is flattened as an alpha channel is."""
    buffer = io.BytesIO()
    Image.new("RGB", (800, 1000), (0, 255, 0)).save(buffer, format="PNG", transparency=(0, 255, 0))
    pixel = _open(_process(buffer.getvalue(), FULL)).convert("RGB").getpixel((240, 300))
    assert isinstance(pixel, tuple) and min(pixel) > 245


def test_a_phone_jpeg_read_as_mpo_is_accepted() -> None:
    """The cold read: a JPEG with a second picture in an MPF segment opens
    as "MPO"; the first frame is kept."""
    buffer = io.BytesIO()
    first = Image.new("RGB", (800, 1000), (200, 30, 60))
    first.save(buffer, format="MPO", save_all=True, append_images=[Image.new("RGB", (80, 100))])
    assert Image.open(io.BytesIO(buffer.getvalue())).format == "MPO"
    saved = _open(_process(buffer.getvalue(), FULL)).convert("RGB")
    pixel = saved.getpixel((240, 300))
    assert isinstance(pixel, tuple) and pixel[0] > 180 and pixel[2] < 90


def test_a_color_profile_is_converted_to_srgb_and_not_kept(monkeypatch: pytest.MonkeyPatch) -> None:
    """The cold read: the profile is dropped, so the pixels are converted
    to sRGB first. Pillow builds no Display P3 profile, so the conversion
    is watched rather than measured."""
    srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    buffer = io.BytesIO()
    Image.new("RGB", (800, 1000), (200, 30, 60)).save(buffer, format="JPEG", icc_profile=srgb)
    calls: list[str] = []
    real = ImageCms.profileToProfile

    def watched(image: Image.Image, *args: object, **kwargs: object) -> Image.Image | None:
        calls.append(image.mode)
        return real(image, *args, **kwargs)  # pyright: ignore[reportArgumentType, reportCallIssue]  -- passed through

    monkeypatch.setattr(ImageCms, "profileToProfile", watched)
    saved = _open(_process(buffer.getvalue(), FULL))
    assert calls == ["RGB"]
    assert "icc_profile" not in saved.info
    pixel = saved.convert("RGB").getpixel((240, 300))
    assert isinstance(pixel, tuple) and abs(pixel[0] - 200) < 8 and abs(pixel[1] - 30) < 8


def _pattern() -> Image.Image:
    """1000 by 1000 of distinct tiles, so a shift or a stretch shows."""
    image = Image.new("RGB", (1000, 1000))
    for i in range(0, 1000, 50):
        for j in range(0, 1000, 50):
            image.paste(((i * 5) % 256, (j * 5) % 256, ((i + j) * 3) % 256), (i, j, i + 50, j + 50))
    return image


@pytest.mark.parametrize("angle", [0, 30, 77, 80, 85, 90, -90, 103, 135, 180, -135])
def test_the_window_is_cut_at_its_own_size_and_matches_the_turned_photo(angle: float) -> None:
    """The cold read: near a quarter turn the window came out short and was
    stretched to 480 x 600. Against the whole photo turned the slow way,
    the window is the same size and the same picture at every angle."""
    image = _pattern()
    frame = Frame(500, 500, 400, angle=angle)
    window = photos._window(image, frame)  # pyright: ignore[reportPrivateUsage]  -- the step under test
    assert window.size == (400, 500)
    whole = image.rotate(-angle, resample=Image.Resampling.BICUBIC, center=(500, 500))
    expected = whole.crop((300, 250, 700, 750))
    diff = ImageStat.Stat(ImageChops.difference(window, expected)).mean
    assert max(diff) < 1.5, diff
