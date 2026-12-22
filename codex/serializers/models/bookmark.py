"""Page bookmark serializers."""

from rest_framework.fields import CharField
from rest_framework.serializers import Serializer

from codex.choices.limits import BOOKMARK_NAME_MAX_LENGTH
from codex.models.bookmark import Bookmark
from codex.serializers.models.base import BaseModelSerializer


class BookmarkSerializer(BaseModelSerializer):
    """One page bookmark as the reader lists it."""

    class Meta(BaseModelSerializer.Meta):
        """Configure the model."""

        model = Bookmark
        fields = ("page", "name")


class BookmarkNameSerializer(Serializer):
    """The body of a bookmark write: its name, empty for none."""

    name = CharField(
        allow_blank=True,
        default="",
        max_length=BOOKMARK_NAME_MAX_LENGTH,
        required=False,
    )
