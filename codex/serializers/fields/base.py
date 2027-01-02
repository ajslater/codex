"""Base Fields."""

from abc import ABC
from collections.abc import Sequence
from typing import Final

from rest_framework.fields import ChoiceField

# What the API schema says of a url that can be blank. drf-spectacular says
# ``oneOf`` of the same two, and a blank is both to a validator that does not
# check formats, as few do.
URL_OR_BLANK: Final = {
    "anyOf": [{"type": "string", "format": "uri"}, {"type": "string", "maxLength": 0}]
}


class CodexChoiceField(ChoiceField, ABC):
    """Valid class choices."""

    class_choices: Sequence[str] = ()

    def __init__(self, **kwargs) -> None:
        """Initialize with choices."""
        super().__init__(choices=self.class_choices, **kwargs)
