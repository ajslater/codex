"""
Operations whose responses the API schema does not describe truthfully.

There are none, so every response that a test receives has to match the schema.
Keep it so: when a test fails because a response does not, fix the schema, or
the view if that is what is wrong, instead of listing the operation here.

An entry, by area, is a method, the path as the schema spells it and the status
that was sent, such as ``"GET /api/v4/version 200"``.
:mod:`tests.api_schema_check` lets these mismatch and nothing else, and a full
run of the suite fails on an entry that no longer does.
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

EXEMPT: Final[Mapping[str, tuple[str, ...]]] = MappingProxyType({})
