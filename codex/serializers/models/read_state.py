"""ReadState Model Serializers."""

from codex.models.read_state import ReadState
from codex.serializers.models.base import BaseModelSerializer


class ReadStateSerializer(BaseModelSerializer):
    """Serializer ReadState."""

    class Meta(BaseModelSerializer.Meta):
        """Configure the model."""

        model = ReadState
        fields = (
            "finished",
            "page",
        )


class ReadStateFinishedSerializer(BaseModelSerializer):
    """The finished field of the ReadState."""

    class Meta(BaseModelSerializer.Meta):
        """Model spec."""

        model = ReadState
        fields = ("finished",)
