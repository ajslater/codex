"""
The OpenAPI schema class of every view: it describes what is on the wire.

drf-spectacular reads serializers, so it misses what codex does around them.
:class:`CodexAutoSchema` adds the ``{data, meta, errors}`` envelope that
:class:`~codex.views.envelope.EnvelopeJSONRenderer` puts on a response, and
the camelCase query params that ``JSONFieldSerializer`` accepts. The
camelCase keys inside bodies come from drf-spectacular's own hook in
``SPECTACULAR_SETTINGS``.

The extensions describe what drf-spectacular misreads in single fields,
serializers and views, and how each of codex's own authentication classes logs
in. They register themselves when this module loads, which is always before a
view is described, since :class:`CodexAutoSchema` is what describes it.
"""

import re
from typing import Any, Final, cast, override

from djangorestframework_camel_case.util import camelize_re, underscore_to_camel
from drf_spectacular.extensions import (
    OpenApiAuthenticationExtension,
    OpenApiSerializerExtension,
    OpenApiSerializerFieldExtension,
    OpenApiViewExtension,
)
from drf_spectacular.openapi import AutoSchema
from drf_spectacular.plumbing import ResolvedComponent, force_instance
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.serializers import Serializer
from rest_framework.views import APIView

from codex.serializers.detail import INPUT_REFUSAL, DetailSerializer
from codex.serializers.mixins import JSONFieldSerializer
from codex.views.envelope import ENVELOPE_KEYS, EnvelopeJSONRenderer

_JSON: Final = "application/json"
_SEE_OTHER: Final = "303"
CLIENT_ERROR: Final = "4XX"
_ERROR_CODE_PREFIXES: Final = ("4", "5")
# HTTP gives these no body, whatever the view returns.
_BODILESS_CODES: Final = frozenset({"204", "304"})

# One authentication class, two places to send the key.
_STATS_KEY_SCHEMES: Final = ["statsKeyQueryAuth", "statsKeyBearerAuth"]

_ERROR_OBJECT: Final = {
    "type": "object",
    "required": ["status", "title", "detail"],
    "properties": {
        "status": {"type": "string", "description": "The HTTP status code."},
        "title": {"type": "string", "description": "The HTTP reason phrase."},
        "detail": {
            "type": ["string", "object", "array"],
            "additionalProperties": {},
            "items": {"type": "array", "items": {"type": "string"}},
            "description": (
                "A message, or each rejected field's messages. An array of"
                " arrays of messages for a new password that is too weak."
            ),
        },
    },
}


def component(name: str, schema: dict[str, Any]) -> ResolvedComponent:
    """Name a schema that no serializer describes."""
    return ResolvedComponent(
        name=name, type=ResolvedComponent.SCHEMA, schema=schema, object=name
    )


_ERROR: Final = component("EnvelopeError", _ERROR_OBJECT)


def _envelope(properties: dict[str, Any]) -> dict[str, Any]:
    """Build the envelope's schema, as the renderer fills in its keys."""
    return {
        "type": "object",
        "required": ["data", "meta", "errors"],
        "properties": {
            "data": {"type": "null"},
            "meta": {"type": "object", "additionalProperties": {}},
            "errors": {"type": "array", "items": _ERROR.ref},
            **properties,
        },
    }


_ERROR_ENVELOPE: Final = component(
    "ErrorEnvelope",
    _envelope(
        {
            "data": {
                "type": ["array", "null"],
                "items": {},
                "description": (
                    "The messages of an error raised with a bare message or"
                    " list, which leaves `errors` empty. Null otherwise."
                ),
            }
        }
    ),
)


class OrderByFieldExtension(OpenApiSerializerFieldExtension):
    """
    Describe the blank sort key of settings that never had one set.

    The server sends it, but refuses it as input, so the field itself can't
    allow it.
    """

    target_class = "codex.serializers.fields.browser.OrderByField"

    @override
    def map_serializer_field(self, auto_schema, direction) -> dict[str, Any]:
        """Add the blank key to what is sent."""
        schema = auto_schema._map_serializer_field(  # noqa: SLF001
            self.target, direction, bypass_extensions=True
        )
        if direction == "response":
            schema = {**schema, "enum": [*schema["enum"], ""]}
        return schema


class GroupExcludeFieldExtension(OpenApiSerializerFieldExtension):
    """
    Describe the null that a group sends if nothing says what it does.

    As with the blank sort key, the server refuses it as input.
    """

    target_class = "codex.serializers.admin.groups.GroupExcludeField"

    @override
    def map_serializer_field(self, auto_schema, direction) -> dict[str, Any]:
        """Add null to what is sent."""
        schema = auto_schema._map_serializer_field(  # noqa: SLF001
            self.target, direction, bypass_extensions=True
        )
        if direction == "response":
            schema = {**schema, "type": [schema["type"], "null"]}
        return schema


class BrowserRowExtension(OpenApiSerializerExtension):
    """Leave a table row open to the columns that the viewer chose."""

    target_class = "codex.serializers.browser.page.BrowserRowSerializer"

    @override
    def map_serializer(self, auto_schema, direction) -> dict[str, Any]:
        """Let the row have other keys."""
        schema = auto_schema._map_serializer(  # noqa: SLF001
            self.target, direction, bypass_extensions=True
        )
        return {**schema, "additionalProperties": {}}


class UniversalKeyBearerScheme(OpenApiAuthenticationExtension):
    """Describe the Bearer key that the whole API takes."""

    target_class = "codex.authentication.ApiKeyBearerAuthentication"
    name = "universalKeyBearerAuth"

    @override
    def get_security_definition(self, auto_schema) -> dict[str, Any]:
        """Describe the header."""
        return {
            "type": "http",
            "scheme": "bearer",
            "description": "A universal key.",
        }


class ReaderKeyBearerScheme(OpenApiAuthenticationExtension):
    """Describe the Bearer keys that OPDS takes."""

    target_class = "codex.authentication.ReaderKeyBearerAuthentication"
    name = "readerKeyBearerAuth"

    @override
    def get_security_definition(self, auto_schema) -> dict[str, Any]:
        """Describe the header."""
        return {
            "type": "http",
            "scheme": "bearer",
            "description": "A device key or a universal key.",
        }


class OPDSBasicScheme(OpenApiAuthenticationExtension):
    """Describe the Basic credentials that OPDS takes."""

    target_class = "codex.authentication.ReaderKeyBasicAuthentication"
    name = "opdsBasicAuth"

    @override
    def get_security_definition(self, auto_schema) -> dict[str, Any]:
        """Describe the header."""
        return {
            "type": "http",
            "scheme": "basic",
            "description": (
                "A username, with one of that user's device or universal keys or"
                " the account password as the password."
            ),
        }


class StatsKeyScheme(OpenApiAuthenticationExtension):
    """Describe the two places that the admin stats take a stats key from."""

    target_class = "codex.authentication.StatsKeyAuthentication"
    name = _STATS_KEY_SCHEMES

    @override
    def get_security_requirement(self, auto_schema) -> list[dict[str, list[Any]]]:
        """Ask for either one, where the default is to ask for both."""
        return [{name: []} for name in _STATS_KEY_SCHEMES]

    @override
    def get_security_definition(self, auto_schema) -> list[dict[str, Any]]:
        """Describe the query param and the header, in the order of the names."""
        owner = "The stats key of an active admin, while Stats API keys are on."
        return [
            {
                "type": "apiKey",
                "in": "query",
                "name": "apiKey",
                "description": f"{owner} Used instead of a Bearer key if both are sent.",
            },
            {"type": "http", "scheme": "bearer", "description": owner},
        ]


class RemoteUserScheme(OpenApiAuthenticationExtension):
    """Describe the proxy's header, which only ``auth.remote_user`` turns on."""

    target_class = "codex.authentication.HttpRemoteUserAuthentication"
    name = "remoteUserAuth"

    @override
    def get_security_definition(self, auto_schema) -> dict[str, Any]:
        """Describe the header."""
        return {
            "type": "apiKey",
            "in": "header",
            "name": "Remote-User",
            "description": "The username, set by the reverse proxy that logged it in.",
        }


class RestRegistrationExtension(OpenApiViewExtension):
    """
    Describe what rest-registration's views answer with.

    drf-spectacular takes their input serializer for their output. Only the
    schema generator sees the replacement: requests go to the view itself.
    """

    target_class = "rest_registration.api.views.base.BaseAPIView"
    match_subclasses = True

    @override
    def view_replacement(self) -> type[APIView]:
        """Describe a message, unless the view's method describes itself."""

        @extend_schema(responses={200: DetailSerializer, "4XX": INPUT_REFUSAL})
        class Described(self.target):
            """The view, described."""

        return Described


def _camelize(name: str) -> str:
    """Spell a name as the camelCase renderer does."""
    return re.sub(camelize_re, underscore_to_camel, name)


class CodexAutoSchema(AutoSchema):
    """Describe the envelope and the query params as they are on the wire."""

    # Set when drf-spectacular found no serializer: it reported an error, and
    # a missing body then means unknown, not empty.
    _unknown_response = False

    @override
    def _tokenize_path(self) -> list[str]:
        """
        Keep the path's variables in the operation id.

        One view often serves a path with and without ``parent_ids``. Without
        the variables both get one id, and a numeral suffix that depends on
        what other paths exist.
        """
        path = re.sub(self.path_prefix, "", self.path, flags=re.IGNORECASE)
        return [token.strip("{}") for token in path.split("/") if token]

    @override
    def _process_override_parameters(self, direction="request"):
        """
        Name ``JSONFieldSerializer`` params in camelCase.

        It underscoreizes its keys, so both spellings work; the web client
        sends camelCase. Plain serializers read the query string as is, so
        their snake_case names are already right.
        """
        params = super()._process_override_parameters(direction)
        for parameter in self.get_override_parameters():
            serializer = force_instance(parameter)
            if isinstance(serializer, JSONFieldSerializer):
                self._follow_json_serializer(params, serializer)
        return params

    @staticmethod
    def _follow_json_serializer(params, serializer: JSONFieldSerializer) -> None:
        for name, field in serializer.fields.items():
            param = params.pop((name, OpenApiParameter.QUERY), None)
            if param is None or field.read_only:
                # The server ignores a read only field that is sent to it.
                continue
            param["name"] = _camelize(name)
            if param["name"] != name:
                param["description"] = f"`{name}` works too."
            if name in serializer.JSON_FIELDS:
                # One JSON string, not a form-style exploded object.
                param["content"] = {_JSON: {"schema": param.pop("schema")}}
            params[param["name"], OpenApiParameter.QUERY] = param

    @override
    def get_response_serializers(self):
        """Note when there is no serializer to describe the response."""
        serializers = super().get_response_serializers()
        self._unknown_response = serializers is None
        return serializers

    @override
    def _map_basic_serializer(self, serializer, direction):
        """
        Let a read only field be declared optional.

        drf-spectacular calls every read only field required, but the server
        leaves out one that the object lacks. ``required=False`` says so.
        """
        serializer = cast("Serializer", force_instance(serializer))
        schema = super()._map_basic_serializer(serializer, direction)
        optional = {
            name
            for name, field in serializer.fields.items()
            if field._kwargs.get("required") is False  # noqa: SLF001
        }
        if required := set(schema.pop("required", ())) - optional:
            schema["required"] = sorted(required)
        return schema

    @override
    def _is_list_view(self, serializer=None) -> bool:
        """Know the list action of the async viewsets too."""
        return getattr(self.view, "action", None) == "alist" or super()._is_list_view(
            serializer
        )

    @override
    def _insert_field_validators(self, field, schema) -> None:
        """
        Let a blank match both halves of what describes an email or a URL.

        ``oneOf`` allows only one, but ``format`` is a note, so a blank string
        is an email to most validators.
        """
        super()._insert_field_validators(field, schema)
        if "oneOf" in schema and getattr(field, "allow_blank", False):
            schema["anyOf"] = schema.pop("oneOf")

    def _envelope_media_types(self) -> frozenset[str]:
        """Return the media types this view renders in the envelope."""
        return frozenset(
            renderer.media_type
            for renderer in self.view.get_renderers()
            if isinstance(renderer, EnvelopeJSONRenderer)
        )

    @override
    def _get_response_bodies(self, direction="response"):
        """Add the redirect and error bodies that an enveloped view can send."""
        responses = super()._get_response_bodies(direction)
        if media_types := self._envelope_media_types():
            if redirect := getattr(self.view, "redirect_serializer_class", None):
                responses[_SEE_OTHER] = self._get_response_for_code(
                    redirect, _SEE_OTHER, direction=direction
                )
            self.registry.register_on_missing(_ERROR)
            self.registry.register_on_missing(_ERROR_ENVELOPE)
            responses.setdefault(
                CLIENT_ERROR,
                {
                    "content": {
                        media_type: {"schema": _ERROR_ENVELOPE.ref}
                        for media_type in media_types
                    },
                    "description": "The request was refused.",
                },
            )
        return responses

    def _enveloped(self, serializer, schema: dict[str, Any] | None) -> dict[str, Any]:
        """Wrap a success body's schema as the renderer wraps the body."""
        if schema is None:
            return _envelope({})
        serializer = force_instance(serializer)
        if isinstance(serializer, Serializer) and ENVELOPE_KEYS & set(
            serializer.fields
        ):
            # The view composed its own envelope: the renderer only fills in
            # the keys it left out.
            own = self._map_basic_serializer(serializer, "response")
            return _envelope(own["properties"])
        return _envelope({"data": schema})

    @override
    def _get_response_for_code(
        self, serializer, status_code, media_types=None, direction="response"
    ):
        """
        Wrap what the envelope renderer renders.

        A response declared with its own media types is one that the view
        writes itself, so it goes out as it is.
        """
        response: dict[str, Any] = dict(
            super()._get_response_for_code(
                serializer, status_code, media_types, direction
            )
        )
        enveloped = self._envelope_media_types()
        if media_types or not enveloped or status_code in _BODILESS_CODES:
            return response
        if serializer is None and not self._unknown_response:
            # Declared empty: the renderer still sends the envelope.
            response["content"] = {media_type: {} for media_type in enveloped}
        for media_type in enveloped & response.get("content", {}).keys():
            content = response["content"][media_type]
            content["schema"] = (
                _ERROR_ENVELOPE.ref
                if status_code.startswith(_ERROR_CODE_PREFIXES)
                else self._enveloped(serializer, content.get("schema"))
            )
        return response
