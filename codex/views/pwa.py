"""PWA views."""

from typing import override

from rest_framework.response import Response

from codex.version import VERSION
from codex.views.template import CodexTemplateView


class WebManifestView(CodexTemplateView):
    """Serve the webmanifest spec."""

    template_name = "pwa/manifest.webmanifest"
    content_type = "application/manifest+json"


class ServiceWorkerRegisterView(CodexTemplateView):
    """Serve the serviceworker register javascript."""

    template_name = "pwa/serviceworker-register.js"
    content_type = "application/javascript"


class ServiceWorkerView(CodexTemplateView):
    """Serve the serviceworker javascript."""

    template_name = "pwa/serviceworker.js"
    content_type = "application/javascript"

    @override
    def get(self, *args, **kwargs) -> Response:
        """Name the worker's cache after the running version."""
        return Response(
            data={"version": VERSION},
            status=self.status_code,
            content_type=self.content_type,
        )
