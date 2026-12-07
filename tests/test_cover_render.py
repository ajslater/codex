"""
Cover thumbnails render from real image bytes, JPEG XL pages included.

Issue 1064: a comic whose pages are JPEG XL read fine but showed the
placeholder cover, because the thumbnailer decodes with Pillow and Pillow has
no JPEG XL decoder of its own. comicbox's ``jxl`` extra supplies one. These
are the first tests that push real images through ``_render_cover_thumb``,
plus the cover thread's half of the failure marker's one-day retry window.
"""

from __future__ import annotations

import os
import shutil
import time
import zipfile
from io import BytesIO
from threading import Lock
from typing import TYPE_CHECKING, Final
from unittest.mock import patch

import pytest
from comicbox.images import register_codecs
from loguru import logger
from PIL import Image, ImageStat

from codex.librarian.covers.coverd import CoverThread
from codex.librarian.covers.create import (
    THUMBNAIL_HEIGHT,
    THUMBNAIL_WIDTH,
    _render_cover_thumb,
    _save_cover_to_cache,
)
from codex.librarian.covers.path import FAILED_COVER_RETRY_SECONDS, CoverPathMixin
from codex.librarian.mp_queue import LIBRARIAN_QUEUE
from tests.tmp_dirs import tmp_dir

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path

_TMP_DIR: Final = tmp_dir("codex.tests.cover_render")
# Bigger than a thumbnail in both directions, and cover shaped.
_PAGE_SIZE: Final = (400, 600)
_PK: Final = 1
# A thumbnail's mean grey may drift a level or two in resampling and WEBP.
_GREY_TOLERANCE: Final = 4


@pytest.fixture(autouse=True)
def _tmp_dir() -> Iterator[Path]:
    """Give each test an empty fixture dir and remove it afterwards."""
    _TMP_DIR.mkdir(parents=True, exist_ok=True)
    yield _TMP_DIR
    shutil.rmtree(_TMP_DIR, ignore_errors=True)


def _grey() -> Image.Image:
    """Return a top-to-bottom black-to-white gradient."""
    return Image.linear_gradient("L").resize(_PAGE_SIZE)


def _rgb() -> Image.Image:
    grey = _grey()
    flipped = grey.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    return Image.merge("RGB", (grey, grey.rotate(90), flipped))


def _rgba() -> Image.Image:
    grey = _grey()
    alpha = grey.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    return Image.merge("RGBA", (*_rgb().split(), alpha))


def _sixteen_bit_grey() -> Image.Image:
    """Return the same gradient as ``_grey`` stretched across 16 bits."""
    img = _grey().point(lambda value: value * 257, "I").convert("I;16")
    assert img.getextrema() == (0, 65535)
    return img


def _encode(img: Image.Image, image_format: str, **kwargs) -> bytes:
    # Pillow can only write JXL once the plugin is registered.
    register_codecs()
    buf = BytesIO()
    img.save(buf, image_format, **kwargs)
    return buf.getvalue()


def _jpeg_reconstruction_jxl() -> bytes:
    """
    Return a JPEG losslessly recompressed as JPEG XL.

    What ``cjxl`` does to a JPEG by default, and so what the reporter's
    "lossless" conversion of a comic produced. The plugin only keeps the
    reconstruction data when it opens a JPEG from a file.
    """
    jpeg_path = _TMP_DIR / "source.jpg"
    _rgb().save(jpeg_path, "JPEG", quality=85)
    with Image.open(jpeg_path) as jpeg:
        data = _encode(jpeg, "JXL", lossless_jpeg=True)
    # The JPEG bitstream reconstruction box.
    assert b"jbrd" in data
    return data


_PAGES: Final = (
    pytest.param("jpg", lambda: _encode(_rgb(), "JPEG", quality=85), id="jpeg"),
    pytest.param("jxl", lambda: _encode(_rgb(), "JXL", quality=80), id="jxl-lossy"),
    pytest.param(
        "jxl", lambda: _encode(_rgb(), "JXL", lossless=True), id="jxl-lossless"
    ),
    pytest.param("jxl", lambda: _encode(_grey(), "JXL"), id="jxl-grey"),
    pytest.param("jxl", lambda: _encode(_rgba(), "JXL"), id="jxl-rgba"),
    pytest.param(
        "jxl", lambda: _encode(_sixteen_bit_grey(), "JXL"), id="jxl-16-bit-grey"
    ),
    pytest.param("jxl", _jpeg_reconstruction_jxl, id="jxl-jpeg-reconstruction"),
)


def _make_cbz(name: str, ext: str, page: bytes) -> Path:
    """Write a two-page CBZ whose first page, the cover, is ``page``."""
    path = _TMP_DIR / f"{name}.cbz"
    with zipfile.ZipFile(path, "w") as cbz:
        cbz.writestr(f"page-001.{ext}", page)
        cbz.writestr("page-002.jpg", _encode(Image.new("RGB", (8, 8)), "JPEG"))
    return path


def _render(source: Path, *, custom: bool = False) -> Path:
    """Render ``source`` and return its thumbnail, asserting no error."""
    cover_path = _TMP_DIR / "covers" / f"{source.stem}.webp"
    result = _render_cover_thumb((_PK, str(source), str(cover_path), custom))
    assert result == (_PK, str(cover_path), None)
    return cover_path


def _assert_thumbnail(cover_path: Path) -> float:
    """Assert a WEBP within thumbnail bounds; return its mean grey level."""
    with Image.open(cover_path) as thumb:
        assert thumb.format == "WEBP"
        assert thumb.width <= THUMBNAIL_WIDTH
        assert thumb.height <= THUMBNAIL_HEIGHT
        return ImageStat.Stat(thumb.convert("L")).mean[0]


@pytest.mark.parametrize(("ext", "encode"), _PAGES)
def test_cover_page_renders(ext: str, encode: Callable[[], bytes]) -> None:
    """Each kind of first page becomes a WEBP thumbnail."""
    page = encode()
    if ext == "jxl":
        with Image.open(BytesIO(page)) as img:
            assert img.format == "JXL"

    _assert_thumbnail(_render(_make_cbz("comic", ext, page)))


def test_sixteen_bit_grey_keeps_its_tones() -> None:
    """
    A 16-bit page is scaled to 8 bits, not clipped.

    Pillow narrows 16-bit greyscale by clipping every value over 255, which
    turned this gradient almost entirely white.
    """
    eight_bit = _assert_thumbnail(
        _render(_make_cbz("eight", "jxl", _encode(_grey(), "JXL")))
    )
    sixteen_bit = _assert_thumbnail(
        _render(_make_cbz("sixteen", "jxl", _encode(_sixteen_bit_grey(), "JXL")))
    )

    assert abs(sixteen_bit - eight_bit) < _GREY_TOLERANCE


def test_custom_cover_jxl_renders() -> None:
    """An uploaded JPEG XL custom cover is read straight from its file."""
    source = _TMP_DIR / "custom.jxl"
    source.write_bytes(_encode(_rgb(), "JXL", quality=80))

    _assert_thumbnail(_render(source, custom=True))


def _age(path: Path, seconds: float) -> None:
    then = time.time() - seconds
    os.utime(path, (then, then))


def _write_marker(path: Path, age: float = 0) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"")
    if age:
        _age(path, age)


def test_repeat_failure_restarts_the_retry_window() -> None:
    """A retried render that fails again freshens its marker, not re-enqueues."""
    cbz = _make_cbz("broken", "jpg", b"not an image")
    cover_path = _TMP_DIR / "covers" / "broken.webp"
    _write_marker(cover_path, 2 * FAILED_COVER_RETRY_SECONDS)
    assert CoverPathMixin.is_cover_pending(cover_path)

    _pk, _path, error = _render_cover_thumb((_PK, str(cbz), str(cover_path), False))

    assert error
    assert not cover_path.stat().st_size
    assert not CoverPathMixin.is_cover_pending(cover_path)


def test_failure_never_replaces_a_cover() -> None:
    """A late failure leaves a good thumbnail and its validators alone."""
    cover_path = _TMP_DIR / "covers" / "good.webp"
    cover_path.parent.mkdir(parents=True)
    cover_path.write_bytes(b"cover bytes")
    _age(cover_path, 2 * FAILED_COVER_RETRY_SECONDS)
    before = cover_path.stat()

    _save_cover_to_cache(str(cover_path), b"")

    after = cover_path.stat()
    assert cover_path.read_bytes() == b"cover bytes"
    assert after.st_mtime_ns == before.st_mtime_ns


def test_filter_pending_pks_retries_only_stale_markers() -> None:
    """The cover thread skips a fresh marker and retries a day-old one."""
    fresh, stale, absent, done = 1, 2, 3, 4
    with patch.object(CoverPathMixin, "COVERS_ROOT", _TMP_DIR / "covers"):
        _write_marker(CoverPathMixin.get_cover_path(fresh, custom=False))
        _write_marker(
            CoverPathMixin.get_cover_path(stale, custom=False),
            2 * FAILED_COVER_RETRY_SECONDS,
        )
        done_path = CoverPathMixin.get_cover_path(done, custom=False)
        done_path.parent.mkdir(parents=True, exist_ok=True)
        done_path.write_bytes(b"cover bytes")
        _age(done_path, 2 * FAILED_COVER_RETRY_SECONDS)
        thread = CoverThread(logger, LIBRARIAN_QUEUE, Lock())

        pending = thread._filter_pending_pks(  # noqa: SLF001
            (fresh, stale, absent, done), custom=False
        )

    assert pending == [stale, absent]
