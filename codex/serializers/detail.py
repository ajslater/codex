"""What DRF, and the views built on it that add no envelope, answer with."""

from typing import Final

from drf_spectacular.utils import OpenApiResponse
from rest_framework.fields import CharField
from rest_framework.serializers import Serializer

_REFUSED: Final = "The request was refused."


class DetailSerializer(Serializer):
    """What was done, or why it was not."""

    detail = CharField(read_only=True)


# A refusal by a view that reads no input.
DETAIL_REFUSAL: Final = OpenApiResponse(DetailSerializer, description=_REFUSED)
# A refusal by a view that does.
INPUT_REFUSAL: Final = OpenApiResponse(
    {
        "type": "object",
        "properties": {"detail": {"type": "string"}},
        "additionalProperties": {"type": "array", "items": {"type": "string"}},
        "description": "A message, or each rejected field's messages.",
    },
    description=_REFUSED,
)
