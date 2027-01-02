"""
The OpenAPI schema class of the admin views that speak JSON:API.

Their serializers describe flat objects, which the JSON:API renderer and parser
take apart: see :mod:`codex.views.admin.json_api`.
"""

from copy import copy
from typing import Any, Final, override

from drf_spectacular.plumbing import (
    ResolvedComponent,
    build_array_type,
    build_object_type,
    force_instance,
)
from drf_spectacular.utils import Direction
from rest_framework.relations import ManyRelatedField
from rest_framework_json_api.utils import (
    format_field_name,
    get_related_resource_type,
    get_resource_type_from_serializer,
    is_relationship_field,
)

from codex.serializers.detail import INPUT_REFUSAL
from codex.views.schema import CLIENT_ERROR, CodexAutoSchema, component

_ERRORS: Final = component(
    "JSONAPIErrors",
    build_object_type(
        properties={"errors": INPUT_REFUSAL.response}, required=["errors"]
    ),
)


def _document(data: dict[str, Any]) -> dict[str, Any]:
    """Describe a JSON:API document: everything is in its ``data``."""
    return build_object_type(properties={"data": data}, required=["data"])


def _identifier(resource_type: str) -> dict[str, Any]:
    """Describe what names another resource."""
    return build_object_type(
        properties={
            "type": {"type": "string", "const": resource_type},
            "id": {"type": "string"},
        },
        required=["type", "id"],
    )


def _relationship(field) -> dict[str, Any]:
    """Describe the resource, or the resources, that a field refers to."""
    identifier = _identifier(get_related_resource_type(field))
    if not isinstance(field, ManyRelatedField):
        return _document({"oneOf": [identifier, {"type": "null"}]})
    count = build_object_type(
        properties={"count": {"type": "integer"}}, required=["count"]
    )
    return build_object_type(
        properties={"data": build_array_type(identifier), "meta": count},
        required=["data", "meta"],
    )


class JSONAPIAutoSchema(CodexAutoSchema):
    """Describe a serializer's fields where JSON:API puts them."""

    def _register(self, name: str, schema: dict[str, Any]) -> ResolvedComponent:
        described = component(name, schema)
        self.registry.register_on_missing(described)
        return described

    def _attributes(self, name: str, serializer) -> ResolvedComponent:
        """
        Describe the fields that are sent, less those that are relationships.

        They are all there, though the same fields may be optional as input.
        Only a read only field is left out, if it is declared optional.
        """
        schema = self._map_basic_serializer(serializer, "response")
        sent = {
            field_name: field
            for field_name, field in serializer.fields.items()
            if not (field.write_only or is_relationship_field(field))
        }
        schema["properties"] = {
            field_name: schema["properties"][field_name] for field_name in sent
        }
        schema["required"] = sorted(
            field_name
            for field_name, field in sent.items()
            if not (field.read_only and field._kwargs.get("required") is False)  # noqa: SLF001
        )
        return self._register(f"{name}Attributes", schema)

    def _resource(self, serializer) -> ResolvedComponent:
        """
        Describe the resource that the renderer makes of an object.

        Some views let their input be partial, which the output never is.
        """
        serializer = copy(serializer)
        serializer.partial = False
        name = self._get_serializer_name(serializer, "response")
        properties = {
            **_identifier(get_resource_type_from_serializer(serializer))["properties"],
            "attributes": self._attributes(name, serializer).ref,
        }
        relationships = {
            format_field_name(field_name): _relationship(field)
            for field_name, field in serializer.fields.items()
            if is_relationship_field(field)
        }
        if relationships:
            properties["relationships"] = build_object_type(
                properties=relationships, required=list(relationships)
            )
        schema = build_object_type(properties=properties, required=list(properties))
        return self._register(f"{name}Resource", schema)

    def _content(self, schema: dict[str, Any]) -> dict[str, Any]:
        return {
            media_type: {"schema": schema}
            for media_type in self.map_renderers("media_type")
        }

    @override
    def _get_response_for_code(
        self, serializer, status_code, media_types=None, direction="response"
    ):
        """Describe the resource, or the array of them: the renderer drops pages."""
        sent: Any = force_instance(serializer)
        data = self._resource(sent).ref
        if self._is_list_view(sent):
            data = build_array_type(data)
        return {"content": self._content(_document(data)), "description": ""}

    @override
    def _get_response_bodies(self, direction: Direction = "response"):
        """Add the refusals."""
        self.registry.register_on_missing(_ERRORS)
        return {
            **super()._get_response_bodies(direction),
            CLIENT_ERROR: {
                "content": self._content(_ERRORS.ref),
                "description": INPUT_REFUSAL.description,
            },
        }

    @override
    def _get_request_for_media_type(self, serializer, direction="request"):
        """
        Describe the fields to set, which are all attributes.

        The parser takes relationships too, but hands the serializer their
        identifiers, where its fields want bare pks.
        """
        attributes, _ = super()._get_request_for_media_type(serializer, direction)
        identifier = _identifier(get_resource_type_from_serializer(serializer))
        properties = {**identifier["properties"], "attributes": attributes}
        if self.method != "PATCH":
            # Only a resource that exists has one. It is the URL's.
            del properties["id"]
        resource = build_object_type(properties=properties, required=list(properties))
        return _document(resource), True
