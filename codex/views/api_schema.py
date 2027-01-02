"""The view that serves the OpenAPI schema."""

from typing import Any, Final

from drf_spectacular.utils import (
    OpenApiResponse,
    extend_schema,
    extend_schema_view,
)
from drf_spectacular.views import SpectacularAPIView

_REFUSED: Final = "The request was refused."


def _refusal(detail: dict[str, Any]) -> OpenApiResponse:
    return OpenApiResponse(
        {"type": "object", "required": ["detail"], "properties": {"detail": detail}},
        description=_REFUSED,
    )


@extend_schema_view(
    get=extend_schema(
        responses={
            200: dict[str, Any],
            # These renderers add no envelope.
            ("4XX", "application/vnd.oai.openapi+json", "application/json"): _refusal(
                {"type": "string"}
            ),
            # YAML writes out the parts of DRF's ``ErrorDetail``.
            ("4XX", "application/vnd.oai.openapi", "application/yaml"): _refusal(
                {
                    "type": "object",
                    "required": ["string", "code"],
                    "properties": {
                        "string": {"type": "string"},
                        "code": {"type": "string"},
                    },
                }
            ),
        }
    )
)
class CodexSchemaView(SpectacularAPIView):
    """
    OpenApi3 schema for this API. Format can be selected via content negotiation.

    - YAML: application/vnd.oai.openapi
    - JSON: application/vnd.oai.openapi+json
    """
