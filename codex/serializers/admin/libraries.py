"""Admin libraries serializers."""

from pathlib import Path

from rest_framework.serializers import (
    BooleanField,
    CharField,
    IntegerField,
    ListField,
    Serializer,
    ValidationError,
)

from codex.models import FailedImport, Library
from codex.serializers.models.base import BaseModelSerializer


class LibrarySerializer(BaseModelSerializer):
    """Library Serializer."""

    # Annotated by AdminLibraryViewSet's queryset; absent on a fresh create.
    comic_count = IntegerField(read_only=True, required=False)
    failed_count = IntegerField(read_only=True, required=False)
    missing_count = IntegerField(read_only=True, required=False)

    class Meta(BaseModelSerializer.Meta):
        """Specify Model."""

        model = Library
        fields = (
            "pk",
            "path",
            "events",
            "last_poll",
            "poll",
            "read_only",
            "poll_every",
            "groups",
            "comic_count",
            "failed_count",
            "missing_count",
        )
        read_only_fields = (
            "last_poll",
            "pk",
            "comic_count",
            "failed_count",
            "missing_count",
        )

    class JSONAPIMeta:
        """JSON:API resource_name for the v4 admin renderer."""

        resource_name = "libraries"

    def validate_path(self, path):
        """Validate new library paths; an existing library's path is fixed."""
        if self.instance is not None:
            if path == self.instance.path:
                return path
            reason = "A library's folder cannot be changed."
            raise ValidationError(reason)
        ppath = Path(path).resolve()
        if not ppath.is_dir():
            reason = "Not a valid folder on this server"
            raise ValidationError(reason)
        existing_path_strs = Library.objects.values_list("path", flat=True)
        for existing_path_str in existing_path_strs:
            # A stored path may run through a symlink: compare real folders.
            existing_path = Path(existing_path_str).resolve()
            if existing_path.is_relative_to(ppath):
                reason = "Parent of existing library path"
                raise ValidationError(reason)
            if ppath.is_relative_to(existing_path):
                reason = "Child of existing library path"
                raise ValidationError(reason)
        return path


class FailedImportSerializer(BaseModelSerializer):
    """Failed Import Serializer."""

    # The failure reason is stored in the inherited ``name`` field
    # (see FailedImport.set_reason); expose it under a clearer alias.
    reason = CharField(source="name", read_only=True)

    class Meta(BaseModelSerializer.Meta):
        """Specify Model."""

        model = FailedImport
        fields = ("pk", "path", "created_at", "reason")
        read_only_fields = ("pk", "path", "created_at")

    class JSONAPIMeta:
        """JSON:API resource_name for the v4 admin renderer."""

        resource_name = "failed-imports"


class AdminFolderListSerializer(Serializer):
    """Get a list of dirs."""

    root_folder = CharField(read_only=True)
    # Null at a filesystem root, which has no parent.
    parent_folder = CharField(read_only=True, allow_null=True)
    folders = ListField(child=CharField(read_only=True))


class AdminFolderSerializer(Serializer):
    """Validate a dir."""

    path = CharField(default=".")
    show_hidden = BooleanField(default=False)

    def validate_path(self, path):
        """Validate the path is an existing directory."""
        ppath = Path(path)
        if not ppath.resolve().is_dir():
            reason = "Not a directory"
            raise ValidationError(reason)
        return path

    def validate_show_hidden(self, show_hidden) -> bool:
        """Snakecase the showHidden field."""
        return (
            show_hidden is True
            or show_hidden == "true"
            or self.initial_data.get("showHidden") == "true"
        )


class FailedImportsSeenSerializer(Serializer):
    """When an admin last cleared the warning. Blank if no one has."""

    seen_at = CharField(read_only=True)
