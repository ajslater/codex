"""
What the admin user data views read and answer with.

These only describe, for the API schema, what the views read and build.
"""

from rest_framework.serializers import (
    BooleanField,
    CharField,
    DictField,
    FloatField,
    IntegerField,
    ListField,
    Serializer,
)


class UserDataExportSerializer(Serializer):
    """How many rows were written."""

    # By table.
    written = DictField(child=IntegerField(), read_only=True)
    total = IntegerField(read_only=True)


class UserDataBackupSerializer(Serializer):
    """A backup to restore from."""

    name = CharField(read_only=True)
    label = CharField(read_only=True)
    size = IntegerField(read_only=True)
    # Seconds since 1970.
    mtime = FloatField(read_only=True)


class UserDataBackupsSerializer(Serializer):
    """The backups, the newest first."""

    backups = UserDataBackupSerializer(many=True, read_only=True)


class UserDataImportInputSerializer(Serializer):
    """The backup to restore, if not the newest, and whether only to try."""

    dry_run = BooleanField(required=False)
    filename = CharField(required=False, allow_blank=True, allow_null=True)


class UserDataImportSerializer(Serializer):
    """What was restored."""

    # By table.
    written = DictField(child=IntegerField(), read_only=True)
    skipped = DictField(child=IntegerField(), read_only=True)
    log_path = CharField(read_only=True)
    # Why each row was skipped.
    unmatched = ListField(child=CharField(), read_only=True)
