"""
The served OpenAPI schema, for tests that hold it to the truth.

* ``api_schema().findings`` is what drf-spectacular reports, by view area.
* :func:`schema_violations` compares one test-client response with the schema's
  description of that operation and status. It is strict: a key that the schema
  does not name is a mismatch too, or an optional field under the wrong name
  would pass.

Tests need not call it: :mod:`tests.api_schema_check` does, for every response
under ``/api/v4/`` that any test receives. :func:`assert_matches_schema` is for
a test that checks against a schema of its own.

What a violation says goes to test output, so it names keys and types and never
quotes a value: a body can hold library contents.
"""

import json
import re
from collections import defaultdict
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from functools import cache, cached_property
from http import HTTPStatus
from typing import Any, Final, NamedTuple

from drf_spectacular.drainage import GENERATOR_STATS
from drf_spectacular.generators import SchemaGenerator
from drf_spectacular.renderers import OpenApiJsonRenderer
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012
from rest_framework.authentication import BaseAuthentication

ERROR: Final = "error"
WARNING: Final = "warning"

# The first match wins. An area is a later PR's worth of views, so tagging is
# apart from the rest of admin.
_AREA_PATTERNS: Final = (
    ("opds", r"/opds"),
    ("auth", r"/api/v4/(auth/|session$)"),
    ("reading lists", r"/api/v4/reading-lists"),
    (
        "metadata and tagging",
        r"/api/v4/(admin/(tag|identifier)|browse/.*/metadata$)",
    ),
    ("admin", r"/api/v4/admin/"),
    ("reader", r"/api/v4/(comics|reader)/"),
    ("browser", r"/api/v4/(browse/|mtime$)"),
)
# Everything else: version, api-urls, and findings about no view at all.
OTHER_AREA: Final = "other"

_VIEW_RE: Final = re.compile(r"(?:Error|Warning) \[(\w+)")
_PATH_RE: Final = re.compile(r"\('(/[^']*)', '\w+'\)")
_URI: Final = "urn:codex:api"
_JSON: Final = "application/json"
_INDEX_RE: Final = re.compile(r"\[\d+\]")
# These messages name properties, not values.
_VALUELESS_MESSAGES: Final = frozenset({"required", "additionalProperties"})


def area_of(path: str) -> str:
    """Name the area that a URL path belongs to."""
    for area, pattern in _AREA_PATTERNS:
        if re.match(pattern, path):
            return area
    return OTHER_AREA


def _forbid_undeclared(node: Any) -> Any:
    """Close every object schema that names its properties."""
    if isinstance(node, dict):
        node = {key: _forbid_undeclared(value) for key, value in node.items()}
        if isinstance(node.get("properties"), dict):
            node.setdefault("additionalProperties", False)
    elif isinstance(node, list):
        node = [_forbid_undeclared(item) for item in node]
    return node


class Finding(NamedTuple):
    """One thing drf-spectacular could not describe."""

    severity: str
    message: str


@dataclass(frozen=True)
class ApiSchema:
    """A generated schema and what came with it."""

    document: dict[str, Any]
    # URLconf route -> path in the document
    paths: dict[str, str]
    findings: dict[str, list[Finding]]
    # The authentication classes of every view in the document
    authenticators: frozenset[type[BaseAuthentication]]

    @cached_property
    def registry(self) -> Registry:
        """The document with every object closed, for validators to refer to."""
        contents = _forbid_undeclared(self.document)
        return Registry().with_resource(
            _URI, Resource.from_contents(contents, default_specification=DRAFT202012)
        )


def _finding_areas(message: str, view_paths: Mapping[str, set[str]]) -> set[str]:
    """
    Place a finding by the URLs of its view.

    The message starts with the view's class name, or, for two operations
    with one id, lists their URLs.
    """
    view = _VIEW_RE.search(message)
    paths = view_paths[view[1]] if view else _PATH_RE.findall(message)
    return {area_of(path) for path in paths} or {OTHER_AREA}


def generate(patterns=None) -> ApiSchema:
    """Generate the schema in this process, of the whole URLconf or ``patterns``."""
    generator = SchemaGenerator(patterns=patterns)
    with GENERATOR_STATS.silence():
        result = generator.get_schema(request=None, public=True)
    reported = [
        *(Finding(ERROR, message) for message in GENERATOR_STATS._error_cache),  # noqa: SLF001
        *(Finding(WARNING, message) for message in GENERATOR_STATS._warn_cache),  # noqa: SLF001
    ]

    paths: dict[str, str] = {}
    view_paths: dict[str, set[str]] = defaultdict(set)
    authenticators: set[type[BaseAuthentication]] = set()
    for path, route, _method, view in generator._get_paths_and_endpoints():  # noqa: SLF001
        paths[route.removeprefix("/")] = path
        view_paths[type(view).__name__].add(path)
        authenticators.update(type(auth) for auth in view.get_authenticators())

    findings: dict[str, list[Finding]] = defaultdict(list)
    for finding in reported:
        for area in _finding_areas(finding.message, view_paths):
            findings[area].append(finding)
    # As it is served: no lazy strings or other Python objects.
    document = json.loads(OpenApiJsonRenderer().render(result, renderer_context={}))
    return ApiSchema(document, paths, dict(findings), frozenset(authenticators))


@cache
def api_schema() -> ApiSchema:
    """Return codex's own schema, generated once per process."""
    return generate()


def _pointer(*tokens: str) -> str:
    escaped = (token.replace("~", "~0").replace("/", "~1") for token in tokens)
    return "/".join(("#", *escaped))


def _type_name(value: Any) -> str:
    """Name a value's JSON type."""
    match value:
        case None:
            return "null"
        case bool():
            return "boolean"
        case int() | float():
            return "number"
        case str():
            return "string"
        case list():
            return "array"
        case _:
            return "object"


def _explain(error: ValidationError) -> Iterator[str]:
    """Say what is wrong and where, without the value."""
    if error.context:
        # None of the alternatives fits: say what is wrong with each.
        for alternative in error.context:
            yield from _explain(alternative)
        return
    if error.validator in _VALUELESS_MESSAGES:
        message = error.message
    else:
        found = _type_name(error.instance)
        message = f"a {found} breaks {error.validator} {error.validator_value!r:.300}"
    # Without its index, since every row of a list tends to say the same.
    yield f"{_INDEX_RE.sub('[]', error.json_path)}: {message}"


def _violations(registry: Registry, pointer: str, body: Any) -> Iterator[str]:
    validator = Draft202012Validator({"$ref": _URI + pointer}, registry=registry)
    for error in validator.iter_errors(body):
        yield from _explain(error)


def _body_violations(
    response, described: Mapping[str, Any], registry: Registry, pointer: str
) -> list[str]:
    """Compare a response's body with the media types described for it."""
    # A stream is left for the test to read.
    if not response.streaming and not response.content:
        return [f"no body, but {sorted(described)} is described"] if described else []
    media_type = response.get("Content-Type", "").split(";")[0]
    if media_type not in described:
        return [f"a {media_type} body, but {sorted(described)} is described"]
    if media_type != _JSON or response.streaming:
        return []
    pointer += _pointer(media_type, "schema").removeprefix("#")
    return list(_violations(registry, pointer, response.json()))


def _schema_path(response, schema: ApiSchema) -> str:
    """Return the path in the schema, or else the route, that a response is for."""
    route = response.resolver_match.route
    return schema.paths.get(route, f"/{route}")


def operation_of(response, schema: ApiSchema | None = None) -> str:
    """Name what a response answers: its method, schema path and status."""
    path = _schema_path(response, schema or api_schema())
    return f"{response.request['REQUEST_METHOD']} {path} {response.status_code}"


def schema_violations(response, schema: ApiSchema | None = None) -> list[str]:
    """Compare a test-client response with the schema; an empty list is a match."""
    schema = schema or api_schema()
    method = response.request["REQUEST_METHOD"].lower()
    path = _schema_path(response, schema)
    operations = schema.document["paths"].get(path, {})
    operation = operations.get(method)
    if operation is None:
        if operations and response.status_code == HTTPStatus.METHOD_NOT_ALLOWED:
            # The schema and the server agree that there is no such method.
            return []
        return [f"{method} {path} is not in the schema"]

    status = str(response.status_code)
    responses = operation["responses"]
    code = status if status in responses else f"{status[0]}XX"
    if code not in responses:
        return [f"{status} is not among the documented {sorted(responses)}"]
    described = responses[code].get("content", {})
    pointer = _pointer("paths", path, method, "responses", code, "content")
    return _body_violations(response, described, schema.registry, pointer)


def mismatch(response, schema: ApiSchema | None = None) -> str:
    """Explain how a response differs from the schema; empty if it does not."""
    violations = schema_violations(response, schema)
    if not violations:
        return ""
    heading = f"{operation_of(response, schema)} is not as the schema describes it:"
    return "\n  ".join((heading, *dict.fromkeys(violations)))


def assert_matches_schema(response, schema: ApiSchema | None = None) -> None:
    """Fail unless the response is what the schema, codex's own by default, says."""
    message = mismatch(response, schema)
    assert not message, message
