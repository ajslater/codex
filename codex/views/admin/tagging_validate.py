"""Admin endpoint for testing online-source credentials."""

from dataclasses import asdict

from comicbox.online_session import OnlineCredentials
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response

from codex.librarian.onlinetag.credential_validator import (
    KNOWN_SOURCES,
    validate_credentials,
)
from codex.librarian.onlinetag.sources import CREDENTIAL_FIELDS
from codex.models import ComicboxTaggingDefaults
from codex.serializers.admin.tagging import (
    TaggingValidateRequestSerializer,
    TaggingValidateResponseSerializer,
)
from codex.views.admin.auth import AdminAPIView


def _merge_credentials(
    defaults: ComicboxTaggingDefaults, overrides: dict[str, str]
) -> OnlineCredentials:
    """Form values win when non-empty; otherwise fall back to stored values."""
    merged = {
        field: overrides[field] or getattr(defaults, field) or ""
        for field in CREDENTIAL_FIELDS
    }
    return OnlineCredentials(**merged)


class AdminTaggingValidateView(AdminAPIView):
    """POST: validate online-source credentials."""

    @extend_schema(
        request=TaggingValidateRequestSerializer,
        responses={200: TaggingValidateResponseSerializer},
    )
    def post(self, request):
        """
        Validate one or all known sources; return per-source ok/error.

        Successful Metron and VerseDB results also carry the account's
        live rate limits (``rate_limits``), read off the validation
        response's ``X-RateLimit-*`` headers.
        """
        request_serializer = TaggingValidateRequestSerializer(data=request.data)
        request_serializer.is_valid(raise_exception=True)
        data = request_serializer.validated_data
        overrides = {field: data.get(field, "") for field in CREDENTIAL_FIELDS}

        defaults = ComicboxTaggingDefaults.objects.get(pk=1)
        creds = _merge_credentials(defaults, overrides)

        source = data.get("source") or ""
        targets = {source} if source else KNOWN_SOURCES
        results = validate_credentials(creds, targets)

        response_serializer = TaggingValidateResponseSerializer(
            {"results": {name: asdict(r) for name, r in results.items()}}
        )
        return Response(response_serializer.data)
