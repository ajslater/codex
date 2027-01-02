"""
The served OpenAPI schema, for tests that hold it to the truth.

* ``api_schema().findings`` is what drf-spectacular reports, by view area.
* :func:`assert_matches_schema` checks one test-client response against the
  schema's description of that operation and status::

      response = self.client.get("/api/v4/session")
      assert_matches_schema(response)

  It is strict: a key that the schema does not name is a mismatch too, or an
  optional field under the wrong name would pass.
"""

import json
import re
from collections import defaultdict
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from functools import cache, cached_property
from typing import Any, Final, NamedTuple

from drf_spectacular.drainage import GENERATOR_STATS
from drf_spectacular.generators import SchemaGenerator
from drf_spectacular.renderers import OpenApiJsonRenderer
from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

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
    for path, route, _method, view in generator._get_paths_and_endpoints():  # noqa: SLF001
        paths[route.removeprefix("/")] = path
        view_paths[type(view).__name__].add(path)

    findings: dict[str, list[Finding]] = defaultdict(list)
    for finding in reported:
        for area in _finding_areas(finding.message, view_paths):
            findings[area].append(finding)
    # As it is served: no lazy strings or other Python objects.
    document = json.loads(OpenApiJsonRenderer().render(result, renderer_context={}))
    return ApiSchema(document, paths, dict(findings))


@cache
def api_schema() -> ApiSchema:
    """Return codex's own schema, generated once per process."""
    return generate()


def _pointer(*tokens: str) -> str:
    escaped = (token.replace("~", "~0").replace("/", "~1") for token in tokens)
    return "/".join(("#", *escaped))


def _violations(registry: Registry, pointer: str, body: Any) -> Iterator[str]:
    validator = Draft202012Validator({"$ref": _URI + pointer}, registry=registry)
    for error in validator.iter_errors(body):
        yield f"{error.json_path}: {error.message[:300]}"


def schema_violations(response, schema: ApiSchema | None = None) -> list[str]:
    """Compare a test-client response with the schema; an empty list is a match."""
    schema = schema or api_schema()
    method = response.request["REQUEST_METHOD"].lower()
    path = schema.paths.get(response.resolver_match.route, "")
    operation = schema.document["paths"].get(path, {}).get(method)
    if operation is None:
        return [f"{method} {response.request['PATH_INFO']} is not in the schema"]

    status = str(response.status_code)
    responses = operation["responses"]
    code = status if status in responses else f"{status[0]}XX"
    if code not in responses:
        return [f"{status} is not among the documented {sorted(responses)}"]
    described = responses[code].get("content", {})
    media_type = response.get("Content-Type", "").split(";")[0]
    if not response.content:
        return [f"no body, but {sorted(described)} is described"] if described else []
    if media_type not in described:
        return [f"a {media_type} body, but {sorted(described)} is described"]
    pointer = _pointer(
        "paths", path, method, "responses", code, "content", media_type, "schema"
    )
    return list(_violations(schema.registry, pointer, response.json()))


def assert_matches_schema(response, schema: ApiSchema | None = None) -> None:
    """Fail unless the response is what the schema, codex's own by default, says."""
    violations = schema_violations(response, schema)
    request = response.request
    sent = f"{request['REQUEST_METHOD']} {request['PATH_INFO']} sent"
    heading = f"{sent} {response.status_code}, which the schema does not describe:"
    assert not violations, "\n".join((heading, *violations))
