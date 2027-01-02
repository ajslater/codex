"""
Operations whose responses the API schema does not describe truthfully yet.

An entry is a method, the path as the schema spells it and the status that was
sent. :mod:`tests.api_schema_check` lets these mismatch and nothing else, and a
full run of the suite fails on an entry that no longer does. So this list only
shrinks: fix the schema, or the view if that is what is wrong, and delete the
entry. An area is done when it has none.

Delete an entry to see what is wrong with it: the tests that get that response
then fail and say so.
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

EXEMPT: Final[Mapping[str, tuple[str, ...]]] = MappingProxyType(
    {
        "admin": (
            "POST /api/v4/admin/custom-covers/bulk-delete 204",
            "POST /api/v4/admin/custom-covers/upload 201",
            "PUT /api/v4/admin/email-settings 200",
            "GET /api/v4/admin/oidc-settings 200",
            "PUT /api/v4/admin/oidc-settings 200",
            "POST /api/v4/admin/oidc-settings/test 200",
            "GET /api/v4/admin/pending-deletes 200",
            "POST /api/v4/admin/pending-deletes/{collection}/{id}/revive 200",
            "GET /api/v4/admin/reading-lists 200",
            "POST /api/v4/admin/reading-lists/bulk 200",
            "POST /api/v4/admin/reading-lists/combine 200",
            "POST /api/v4/admin/reading-lists/import 202",
            "POST /api/v4/admin/reading-lists/preview 200",
            "POST /api/v4/admin/reading-lists/series-mappings 201",
            "DELETE /api/v4/admin/reading-lists/{id} 200",
            "PATCH /api/v4/admin/reading-lists/{id} 200",
            "POST /api/v4/admin/reading-lists/{id}/sources/{source_pk} 200",
            "POST /api/v4/admin/reading-lists/{id}/{action} 200",
            "GET /api/v4/admin/settings-defaults 200",
            "PUT /api/v4/admin/settings-defaults 200",
            "GET /api/v4/admin/settings-defaults/reach 200",
            "GET /api/v4/admin/tasks 200",
            "GET /api/v4/admin/tasks/all 200",
            "PUT /api/v4/admin/throttle-settings 200",
        ),
    }
)
