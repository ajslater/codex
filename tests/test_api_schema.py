"""
The served OpenAPI schema tells the truth, and only gets better at it.

The ratchet counts what drf-spectacular could not describe, per view area. An
area that is not in ``_EXEMPT`` must have no findings, and an exempt one exactly
as many as it lists, so a fix has to lower the number and nothing can raise it.

The schema is generated in this process, not with ``manage.py spectacular``: a
subprocess would start Django again, and its output would have to be parsed to
learn which view a finding is about.

The findings do not say whether the schema is right, only whether
drf-spectacular could make one. :mod:`tests.api_schema_check` holds every
response that any test receives against it, so the other tests here only make
the requests that no other test does, and check the comparison itself.
"""

from collections import Counter
from collections.abc import Iterable, Mapping
from types import MappingProxyType
from typing import Final, override

from django.test import SimpleTestCase, override_settings
from django.urls import path
from drf_spectacular.extensions import OpenApiAuthenticationExtension
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework.authentication import BaseAuthentication, TokenAuthentication
from rest_framework.fields import CharField, DictField, IntegerField
from rest_framework.response import Response
from rest_framework.views import APIView

from codex.authentication import HttpRemoteUserAuthentication
from codex.models import Comic, Folder
from codex.views.envelope import EnvelopeJSONRenderer, envelope
from tests.api_schema import (
    ERROR,
    WARNING,
    Finding,
    api_schema,
    assert_matches_schema,
    generate,
    schema_violations,
)
from tests.api_schema_check import unchecked_responses
from tests.reader_fixtures import PASSWORD, ReaderFixture
from tests.tmp_dirs import tmp_dir

_HTTP_OK: Final = 200
_HTTP_CREATED: Final = 201
_HTTP_BAD_REQUEST: Final = 400
_HTTP_NOT_FOUND: Final = 404
_JSON: Final = "application/json"

# (errors, warnings) still to fix in each area. Only ever lower these; take an
# area out when it has none left.
_EXEMPT: Final[Mapping[str, tuple[int, int]]] = MappingProxyType(
    {
        "admin": (32, 0),
        "auth": (4, 1),
        "metadata and tagging": (15, 2),
        "reading lists": (11, 0),
    }
)


def _advice(count: tuple[int, int], allowed: tuple[int, int]) -> str:
    """Say what to do about an area that is not at its allowed count."""
    if count == (0, 0):
        return "nothing left to fix, remove it from _EXEMPT"
    lower = count[0] <= allowed[0] and count[1] <= allowed[1]
    advice = "lower its numbers in _EXEMPT" if lower else "fix the new ones"
    return f"(errors, warnings) are {count}, not {allowed}: {advice}"


def _ratchet_failures(
    findings: Mapping[str, list[Finding]], exempt: Mapping[str, tuple[int, int]]
) -> list[str]:
    """Explain every area whose findings are not what ``exempt`` lists."""
    failures: list[str] = []
    for area in sorted(findings.keys() | exempt.keys()):
        found = findings.get(area, [])
        severities = Counter(finding.severity for finding in found)
        count = (severities[ERROR], severities[WARNING])
        allowed = exempt.get(area, (0, 0))
        if count != allowed or (area in exempt and not any(count)):
            failures.append(f"{area}: {_advice(count, allowed)}")
            failures.extend(
                f"  {finding.severity}: {finding.message}" for finding in found
            )
    return failures


def _scheme_failures(authenticators: Iterable[type[BaseAuthentication]]) -> list[str]:
    """
    Explain every authentication class without a security scheme of its own.

    drf-spectacular only warns about these, then leaves the class out of the
    schema, or gives it the description of the class it shares a name with.
    """
    failures: list[str] = []
    owners: dict[str, str] = {}
    for authenticator in sorted(authenticators, key=lambda cls: cls.__name__):
        name = authenticator.__name__
        scheme = OpenApiAuthenticationExtension.get_match(authenticator)
        if scheme is None:
            failures.append(f"{name} has no OpenApiAuthenticationExtension")
            continue
        scheme_names = [scheme.name] if isinstance(scheme.name, str) else scheme.name
        for scheme_name in scheme_names:
            owner = owners.setdefault(scheme_name, name)
            if owner != name:
                failures.append(f"{name} and {owner} are both named {scheme_name}")
    return failures


class _UndescribedView(APIView):
    """A view that drf-spectacular finds no serializer for."""

    def get(self, *_args, **_kwargs) -> Response:
        return Response({})


# Inline, since a class with a field named ``data`` hides ``Serializer.data``.
_OWN_ENVELOPE: Final = inline_serializer(
    "OwnEnvelope", {"data": CharField(), "meta": DictField(child=IntegerField())}
)


class _OwnEnvelopeView(APIView):
    """
    A view that composes its own envelope, which the renderer passes through.

    No codex view does today; :func:`codex.views.envelope.envelope` is there for
    the first one.
    """

    authentication_classes = ()
    permission_classes = ()
    renderer_classes = (EnvelopeJSONRenderer,)

    @extend_schema(responses=_OWN_ENVELOPE)
    def get(self, *_args, **_kwargs) -> Response:
        return Response(envelope("x", meta={"total": 1}))


urlpatterns = [
    path("api/v4/browse/planted", _UndescribedView.as_view()),
    path("api/v4/browse/own-envelope", _OwnEnvelopeView.as_view()),
]


class SchemaRatchetTests(SimpleTestCase):
    """The schema's findings can only go down."""

    def test_findings(self) -> None:
        failures = _ratchet_failures(api_schema().findings, _EXEMPT)
        assert not failures, "\n".join(failures)

    def test_a_planted_finding_fails(self) -> None:
        findings = generate(urlpatterns[:1]).findings
        (failure, detail) = _ratchet_failures(findings, {})
        assert failure.startswith("browser: (errors, warnings) are (1, 0), not (0, 0)")
        assert "_UndescribedView" in detail

    def test_a_finished_area_must_leave(self) -> None:
        for listed in ((1, 0), (0, 0)):
            assert _ratchet_failures({}, {"auth": listed}) == [
                "auth: nothing left to fix, remove it from _EXEMPT"
            ]

    def test_an_exempt_area_cannot_keep_slack_or_grow(self) -> None:
        findings = {"auth": [Finding(ERROR, "one")]}
        assert "lower its numbers" in _ratchet_failures(findings, {"auth": (2, 0)})[0]
        assert "fix the new ones" in _ratchet_failures(findings, {"auth": (0, 1)})[0]


class _UndescribedAuthentication(BaseAuthentication):
    """An authentication class that no extension describes."""


class _OtherTokenAuthentication(TokenAuthentication):
    """A class that drf-spectacular describes as its parent, name and all."""


class SchemaSecurityTests(SimpleTestCase):
    """The schema says how to log in, for every way that there is."""

    def test_every_authenticator_has_its_own_scheme(self) -> None:
        # Only among the default classes when auth.remote_user is on.
        authenticators = api_schema().authenticators | {HttpRemoteUserAuthentication}
        failures = _scheme_failures(authenticators)
        assert not failures, "\n".join(failures)

    def test_planted_authenticators_fail(self) -> None:
        planted = (
            TokenAuthentication,
            _OtherTokenAuthentication,
            _UndescribedAuthentication,
        )
        assert _scheme_failures(planted) == [
            "_OtherTokenAuthentication and TokenAuthentication are both named tokenAuth",
            "_UndescribedAuthentication has no OpenApiAuthenticationExtension",
        ]

    def test_stats_key_goes_in_the_query_or_the_header(self) -> None:
        # One requirement each: two in one object would ask for both.
        operation = api_schema().document["paths"]["/api/v4/admin/stats"]["get"]
        assert operation["security"] == [
            {"statsKeyQueryAuth": []},
            {"statsKeyBearerAuth": []},
            {"cookieAuth": []},
            {"universalKeyBearerAuth": []},
        ]


class SchemaParameterTests(SimpleTestCase):
    """Query params have the names the server and the web client share."""

    @staticmethod
    def _query_params(path: str) -> set[str]:
        parameters = api_schema().document["paths"][path]["get"]["parameters"]
        return {param["name"] for param in parameters if param["in"] == "query"}

    def test_json_field_params_are_camel_case(self) -> None:
        names = self._query_params("/api/v4/browse/{collection}")
        assert {"orderBy", "topCollection"} <= names
        assert not any("_" in name for name in names)

    def test_plain_params_stay_as_read(self) -> None:
        assert "read_state" in self._query_params("/api/v4/comics/{id}/pages/{page}")


@override_settings(ROOT_URLCONF=__name__)
class OwnEnvelopeTests(SimpleTestCase):
    """A view's own envelope is described once, with its own meta."""

    def test_own_envelope(self) -> None:
        schema = generate(urlpatterns[1:])
        with unchecked_responses():
            response = self.client.get("/api/v4/browse/own-envelope")
        assert response.json() == {"data": "x", "meta": {"total": 1}, "errors": []}
        assert_matches_schema(response, schema)

        operation = schema.document["paths"]["/api/v4/browse/own-envelope"]["get"]
        content = operation["responses"]["200"]["content"][_JSON]["schema"]
        assert content["properties"]["data"] == {"type": "string"}
        meta = content["properties"]["meta"]
        assert meta["additionalProperties"] == {"type": "integer"}


class SchemaMatchesResponsesTests(ReaderFixture):
    """What the browser and the reader send is what the schema says."""

    TMP_DIR = tmp_dir("codex.tests.api_schema")
    COMIC_PAGE_COUNT = 20

    @override
    def setUp(self) -> None:
        super().setUp()
        self.client.login(username=self.user.username, password=PASSWORD)

    def _check(self, response, status_code: int = _HTTP_OK) -> None:
        assert response.status_code == status_code, response.content
        assert_matches_schema(response)

    def test_reader(self) -> None:
        # The reader reads on through the comic's folder too.
        folder = Folder.objects.create(library=self.library, path=self.library.path)
        Comic.objects.update(parent_folder=folder)
        self._check(self.client.get(f"/api/v4/reader/comics/{self.comic.pk}"))

    def test_reader_settings(self) -> None:
        url = f"/api/v4/comics/{self.comic.pk}/reader-settings"
        self._check(self.client.get(url, {"scopes": "global,series,comics"}))
        body = {"scope": "global", "twoPages": True}
        self._check(self.client.patch(url, data=body, content_type=_JSON))

    def test_bookmarks(self) -> None:
        url = f"/api/v4/comics/{self.comic.pk}/bookmarks/3"
        self._check(self.client.put(url, data={"name": "x"}, content_type=_JSON))
        self._check(self.client.delete(url))

    def test_browser_settings(self) -> None:
        url = "/api/v4/browse/series/settings"
        self._check(self.client.get(url))
        body = {"orderBy": "sort_name"}
        self._check(self.client.patch(url, data=body, content_type=_JSON))
        self._check(self.client.delete(url))

    def test_saved_settings(self) -> None:
        self.client.get("/api/v4/browse/series/settings")
        url = "/api/v4/browse/series/saved-settings"
        for status_code in (_HTTP_CREATED, _HTTP_OK):
            response = self.client.post(url, data={"name": "x"}, content_type=_JSON)
            self._check(response, status_code)
        self._check(self.client.get(url))

    def test_errors(self) -> None:
        # One error object, as most errors are.
        url = "/api/v4/comics/{}/bookmarks".format
        self._check(self.client.get(url(self.private_comic.pk)), _HTTP_NOT_FOUND)
        # A bare message lands in ``data``.
        url = f"/api/v4/comics/{self.comic.pk}/reader-settings"
        params = {"scopes": "arcs", "reading_list_pk": "x"}
        self._check(self.client.get(url, params), _HTTP_BAD_REQUEST)

    def test_a_mismatch_is_reported(self) -> None:
        response = self.client.get(f"/api/v4/comics/{self.comic.pk}/bookmarks")
        assert not schema_violations(response)
        response.json = lambda: {"data": [{"page": "3"}], "meta": {}, "extra": 1}
        violations = "\n".join(schema_violations(response))
        for expected in ("'errors' is a required", "type 'integer'", "'extra'"):
            assert expected in violations
