"""Frontend views."""

from collections.abc import Sequence
from typing import Any

from caseconverter import camelcase
from django.conf import settings
from django.http import HttpRequest
from django.http.request import split_domain_port
from rest_framework.permissions import AllowAny
from rest_framework.renderers import BaseRenderer, TemplateHTMLRenderer
from rest_framework.request import Request
from rest_framework.response import Response

from codex.serializers.route import RouteSerializer
from codex.views.browser.settings import BrowserSettingsBaseView
from codex.views.mixins import UserActiveMixin


def vite_dev_server(request: HttpRequest | Request) -> str:
    """
    Get the Vite dev server's base URL as this request's browser reaches it.

    The browser found this page at the request's host, and Vite listens on
    every interface of the same machine, so that host reaches Vite too. No
    one fixed name does: a browser that macOS denies Local Network access
    cannot look up the machine's ``.local`` name, and ``localhost`` on a
    phone is the phone. ``VITE_HOST`` overrides it for every browser.
    """
    host = settings.VITE_HOST or split_domain_port(request.get_host())[0]
    return f"http://{host}:{settings.VITE_PORT}{settings.STATIC_URL}"


class IndexView(BrowserSettingsBaseView, UserActiveMixin):
    """The main app."""

    permission_classes = (AllowAny,)
    renderer_classes: Sequence[type[BaseRenderer]] = [TemplateHTMLRenderer]
    template_name = "index.html"

    def _get_last_route(self) -> dict:
        """
        Get the last route from the session as a camelCased v4 route.

        Injected raw into ``CODEX.LAST_ROUTE`` (``{{ last_route | safe }}``),
        which bypasses the camelCase renderer — so camelize here to match the
        ``{collection, parentIds, page}`` shape the frontend reads everywhere.
        """
        last_route = self.get_last_route()
        serializer = RouteSerializer(last_route)
        return {camelcase(key): value for key, value in serializer.data.items()}

    def get(self, *_args, **_kwargs) -> Response:
        """Get the app index page."""
        extra_context: dict[str, Any] = {
            "last_route": self._get_last_route(),
        }
        if settings.VITE_HMR:
            extra_context["vite_dev_server"] = vite_dev_server(self.request)
        self.mark_user_active()
        response = Response(extra_context)
        # Force revalidation so deploys with new hashed chunk filenames are
        # picked up immediately. Hashed /static/assets/* files remain
        # immutable-cached via servestatic.
        response["Cache-Control"] = "no-cache"
        return response
