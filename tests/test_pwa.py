"""The web app manifest, its icons and screenshots, and the service worker."""

import json
import re
from pathlib import Path
from typing import Final
from urllib.parse import urlsplit

import pytest
from django.conf import settings
from django.contrib.staticfiles.finders import FileSystemFinder
from django.test import Client, override_settings
from PIL import Image

from codex.version import VERSION

_STATIC_SRC: Final = Path(settings.CODEX_PATH) / "static_src"
_MANIFEST_MEMBERS: Final = frozenset(
    {
        "background_color",
        "description",
        "dir",
        "display",
        "icons",
        "id",
        "lang",
        "name",
        "orientation",
        "scope",
        "screenshots",
        "short_name",
        "start_url",
        "theme_color",
    }
)
_PIL_FORMATS: Final = {"image/webp": "WEBP", "image/jpeg": "JPEG", "image/png": "PNG"}
# Chrome ignores a screenshot outside these limits.
_SCREENSHOT_TYPES: Final = frozenset({"image/jpeg", "image/png"})
_SCREENSHOT_MIN_SIDE: Final = 320
_SCREENSHOT_MAX_SIDE: Final = 3840
_SCREENSHOT_MAX_RATIO: Final = 2.3
_OPAQUE: Final = 255


def _get(path: str) -> str:
    response = Client().get(path)
    assert response.status_code == 200  # noqa: PLR2004
    return response.content.decode()


def _static_file(url: str) -> Path:
    """Find the source file a static url is collected from."""
    assert url.startswith(settings.STATIC_URL), url
    # Only a debug or build run fills in STATICFILES_DIRS.
    with override_settings(STATICFILES_DIRS=[_STATIC_SRC]):
        found = FileSystemFinder().find(url.removeprefix(settings.STATIC_URL))
    assert found, url
    return Path(found)


@pytest.fixture(scope="module")
def manifest() -> dict:
    """Get the rendered manifest."""
    return json.loads(_get("/manifest.webmanifest"))


def test_manifest_members(manifest: dict) -> None:
    """Every member is a standard one, and the id is the default identity."""
    assert set(manifest) == _MANIFEST_MEMBERS
    assert manifest["id"] == manifest["start_url"]


@pytest.mark.parametrize("member", ["icons", "screenshots"])
def test_manifest_images_match_their_files(manifest: dict, member: str) -> None:
    """Every image exists with the size and type the manifest declares."""
    for image in manifest[member]:
        path = _static_file(image["src"])
        if image["type"] == "image/svg+xml":
            assert path.suffix == ".svg"
            assert image["sizes"] == "any"
            continue
        with Image.open(path) as pil_image:
            width, height = pil_image.size
            assert pil_image.format == _PIL_FORMATS[image["type"]], path
        assert image["sizes"] == f"{width}x{height}", path


@pytest.mark.parametrize("purpose", ["any", "maskable"])
def test_manifest_has_install_icons(manifest: dict, purpose: str) -> None:
    """Android wants a 192 and a 512 raster for each purpose."""
    sizes = {icon["sizes"] for icon in manifest["icons"] if icon["purpose"] == purpose}
    assert {"192x192", "512x512"} <= sizes


def test_screenshots_fit_chromes_limits(manifest: dict) -> None:
    """Chrome drops a screenshot of the wrong type or shape."""
    ratios: dict[str, set[float]] = {}
    for shot in manifest["screenshots"]:
        assert shot["type"] in _SCREENSHOT_TYPES
        assert shot["label"]
        width, height = map(int, shot["sizes"].split("x"))
        short, long = sorted((width, height))
        assert short >= _SCREENSHOT_MIN_SIDE
        assert long <= _SCREENSHOT_MAX_SIDE
        assert long <= short * _SCREENSHOT_MAX_RATIO
        ratios.setdefault(shot["form_factor"], set()).add(width / height)
    assert set(ratios) == {"narrow", "wide"}
    assert all(len(ratio) == 1 for ratio in ratios.values())


def test_masked_icons_are_opaque(manifest: dict) -> None:
    """A transparent corner shows up black on iOS and arbitrary on Android."""
    urls = [
        icon["src"]
        for icon in manifest["icons"]
        if icon["purpose"] == "maskable" and icon["type"] != "image/svg+xml"
    ]
    head = (settings.CODEX_PATH / "templates/pwa/headers.html").read_text()
    match = re.search(r"apple-touch-icon\"\s+href=\"{% static '([^']+)' %}", head)
    assert match
    urls.append(settings.STATIC_URL + match.group(1))
    for url in urls:
        with Image.open(_static_file(url)) as image:
            alpha = image.convert("RGBA").getchannel("A")
        right, bottom = alpha.width - 1, alpha.height - 1
        for corner in ((0, 0), (right, 0), (0, bottom), (right, bottom)):
            assert alpha.getpixel(corner) == _OPAQUE, url


@pytest.mark.django_db
def test_opds_sign_in_logo_exists() -> None:
    """The OPDS authentication document links the same app icon."""
    links = json.loads(_get("/opds/auth/v1"))["links"]
    href = next(link["href"] for link in links if link["rel"] == "logo")
    assert _static_file(urlsplit(href).path).name == "app-icon-180.webp"


def test_only_hashed_files_are_cached_for_good() -> None:
    """A file that keeps its name between releases must be fetched again."""
    prefix = settings.SERVESTATIC_STATIC_PREFIX
    immutable = settings.SERVESTATIC_IMMUTABLE_FILE_TEST
    assert immutable("", f"{prefix}/assets/main-v27iCyoy.js")
    assert immutable("", f"{prefix}/assets/VCard-DVXREB2Q.css")
    urls = [
        f"{prefix}/{path.relative_to(_STATIC_SRC).as_posix()}"
        for path in _STATIC_SRC.rglob("*")
        if path.is_file()
    ]
    # The name the icons had, which reads as a hash.
    urls.append(f"{prefix}/img/logo-maskable-180.webp")
    assert [url for url in urls if immutable("", url)] == []


def test_service_worker_names_the_version() -> None:
    """A new release changes the worker, and its offline page exists."""
    script = _get("/serviceworker.js")
    assert f'CACHE_PREFIX + "{VERSION}"' in script
    match = re.search(r'OFFLINE_PATH = "([^"]+)"', script)
    assert match
    assert _static_file(match.group(1)).name == "offline.html"
