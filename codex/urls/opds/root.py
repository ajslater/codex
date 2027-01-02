"""codex:opds URL Configuration."""

from django.urls import include, path, re_path
from django.views.generic.base import RedirectView

from codex.urls.opds import opds_cached, opds_gate
from codex.views.opds.v2.feed import OPDS2StartView

app_name = "opds"

urlpatterns = (
    path(
        "auth/",
        include("codex.urls.opds.authentication"),
        name="auth",
    ),
    path("bin/", include("codex.urls.opds.binary")),
    path("v1.2/", include("codex.urls.opds.v1")),
    # The trailing-slash variant ``/opds/v2.0/`` is mounted via
    # ``codex.urls.opds.v2``; this no-trailing-slash entry mirrors
    # the same cache_page + vary_on_headers composition so the start
    # page benefits from caching at both URLs (sub-plan 01 #1).
    # The API schema lists only the trailing-slash one, which the README gives
    # out: one view at two URLs would be two operations with the same id.
    path(
        "v2.0",
        opds_cached(OPDS2StartView.as_view(schema=None)),
        {"collection": "root", "pks": (), "page": 1},
        name="start",
    ),
    path("v2.0/", include("codex.urls.opds.v2")),
    re_path(r"auth.*", opds_gate(RedirectView.as_view(pattern_name="opds:auth:v1"))),
    re_path(
        r"v?1[\.\d]*", opds_gate(RedirectView.as_view(pattern_name="opds:v1:start"))
    ),
    re_path(
        r"v?2[\.\d]*", opds_gate(RedirectView.as_view(pattern_name="opds:v2:start"))
    ),
    path("", opds_gate(RedirectView.as_view(pattern_name="opds:v1:start"))),
)
