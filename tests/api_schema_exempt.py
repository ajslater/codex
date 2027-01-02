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
        "reader": ("GET /api/v4/comics/{id}/download/{filename} 200",),
        "auth": (
            "GET /api/v4/auth/csrf 200",
            "GET /api/v4/auth/keys 200",
            "POST /api/v4/auth/keys 201",
            "PATCH /api/v4/auth/keys/{id} 200",
            "POST /api/v4/auth/login 200",
            "GET /api/v4/auth/oidc/login 302",
            "GET /api/v4/auth/oidc/login 404",
            "POST /api/v4/auth/password/reset 200",
            "POST /api/v4/auth/password/reset 404",
            "POST /api/v4/auth/password/reset/confirm 200",
            "POST /api/v4/auth/password/reset/confirm 400",
            "POST /api/v4/auth/password/reset/confirm 404",
            "PATCH /api/v4/auth/profile 200",
            "POST /api/v4/auth/register 201",
            "POST /api/v4/auth/register 404",
            "PUT /api/v4/auth/timezone 204",
            "GET /api/v4/session 200",
        ),
        "reading lists": (
            "GET /api/v4/reading-lists/ 200",
            "POST /api/v4/reading-lists/ 201",
            "DELETE /api/v4/reading-lists/{id} 200",
            "PATCH /api/v4/reading-lists/{id} 200",
            "GET /api/v4/reading-lists/{id}/continue 200",
            "POST /api/v4/reading-lists/{id}/duplicate 201",
            "GET /api/v4/reading-lists/{id}/entries 200",
            "POST /api/v4/reading-lists/{id}/entries/accept 200",
            "POST /api/v4/reading-lists/{id}/entries/reorder 200",
            "DELETE /api/v4/reading-lists/{id}/entries/{entry_pk} 200",
            "PATCH /api/v4/reading-lists/{id}/entries/{entry_pk} 200",
            "GET /api/v4/reading-lists/{id}/entries/{entry_pk}/candidates 200",
            "GET /api/v4/reading-lists/{id}/export 200",
            "PATCH /api/v4/reading-lists/{id}/items 200",
        ),
        "browser": (
            "GET /api/v4/browse/{collection} 200",
            "GET /api/v4/browse/{collection}/saved-settings/{id} 200",
            "GET /api/v4/browse/{collection}/settings 200",
            "PATCH /api/v4/browse/{collection}/settings 200",
            "GET /api/v4/browse/{collection}/{parent_ids} 200",
            "GET /api/v4/browse/{collection}/{parent_ids} 303",
        ),
        "metadata and tagging": (
            "GET /api/v4/admin/tag-prompts 200",
            "POST /api/v4/admin/tag-prompts/skip-all 202",
            "POST /api/v4/admin/tag-prompts/{fingerprint} 202",
            "POST /api/v4/admin/tag-sessions/dismiss 202",
            "POST /api/v4/admin/tag-sessions/resume 202",
            "GET /api/v4/admin/tag-sessions/snapshot 200",
            "POST /api/v4/admin/tag-sessions/start 202",
            "POST /api/v4/admin/tag-write 202",
            "DELETE /api/v4/admin/tag-write/errors 200",
            "GET /api/v4/admin/tag-write/errors 200",
            "POST /api/v4/admin/tag-write/preflight 200",
            "GET /api/v4/admin/tagging-defaults 200",
            "PUT /api/v4/admin/tagging-defaults 200",
            "POST /api/v4/admin/tagging-defaults/validate 200",
            "GET /api/v4/browse/{collection}/{parent_ids}/metadata 200",
        ),
        "admin": (
            "GET /api/v4/admin/custom-covers 200",
            "POST /api/v4/admin/custom-covers/bulk-delete 204",
            "POST /api/v4/admin/custom-covers/upload 201",
            "PUT /api/v4/admin/email-settings 200",
            "PATCH /api/v4/admin/flags/{key} 200",
            "PATCH /api/v4/admin/flags/{key} 400",
            "GET /api/v4/admin/groups 200",
            "POST /api/v4/admin/groups 201",
            "POST /api/v4/admin/groups 400",
            "PATCH /api/v4/admin/groups/{id} 200",
            "GET /api/v4/admin/libraries 200",
            "POST /api/v4/admin/libraries 201",
            "POST /api/v4/admin/libraries 400",
            "PATCH /api/v4/admin/libraries/{id} 200",
            "PATCH /api/v4/admin/libraries/{id} 400",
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
            "GET /api/v4/admin/users 200",
            "GET /api/v4/admin/users 403",
            "POST /api/v4/admin/users 201",
            "POST /api/v4/admin/users 400",
            "DELETE /api/v4/admin/users/{id} 400",
            "PATCH /api/v4/admin/users/{id} 400",
            "POST /api/v4/admin/users/{id}/password 202",
            "POST /api/v4/admin/users/{id}/revoke-keys 200",
        ),
        "other": (
            "GET /api/v4/covers/<str:source>/<int:pk> 200",
            "GET /api/v4/schema 403",
        ),
    }
)
