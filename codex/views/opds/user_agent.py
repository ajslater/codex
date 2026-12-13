"""OPDS Get User Agent."""

from rest_framework.request import Request


def get_user_agent_name(request: Request) -> str:
    """
    Parse the client name out of the User-Agent header.

    The name is everything before the first slash, which is all codex
    needs. The build number that follows it once gated OPDS facets for
    Panels, but macOS build 957 and iOS build 956 — one apart,
    interleaved, with nothing else in the header to separate the
    platforms — showed no floor, denylist or allowlist could work.
    Panels renders facets on both platforms now, so the name alone
    marks it facet capable and nothing reads the build.
    """
    name, _, _rest = (request.headers.get("User-Agent") or "").partition("/")
    return name
