"""User serializers."""

from typing import Any, override

from django.contrib.auth.models import User
from rest_framework.serializers import (
    CharField,
    ChoiceField,
    DateTimeField,
    IntegerField,
    ListField,
    PrimaryKeyRelatedField,
    Serializer,
    SerializerMetaclass,
)

from codex.models import AgeRatingMetron
from codex.models.auth import UserAuth
from codex.serializers.models.base import BaseModelSerializer


class PasswordSerializerMixin(metaclass=SerializerMetaclass):
    """Password Serializer Mixin."""

    password = CharField(write_only=True)


class UserChangePasswordSerializer(Serializer, PasswordSerializerMixin):
    """Special User Change Password Serializer."""


class UserKeysRevokedSerializer(Serializer):
    """How many API keys were revoked."""

    revoked = IntegerField(read_only=True)


class UserBulkInputSerializer(Serializer):
    """What to do, and the users to do it to. Describes what the view reads."""

    action = ChoiceField(choices=("delete",))
    ids = ListField(child=IntegerField(), allow_empty=False)


class UserSkippedSerializer(Serializer):
    """A user that was left alone: the admin who asked, or no user at all."""

    id = IntegerField(read_only=True)
    reason = ChoiceField(choices=("self", "not_found"), read_only=True)


class UserBulkResultSerializer(Serializer):
    """The ids that were deleted, and those that were not."""

    deleted = ListField(child=IntegerField(), read_only=True)
    skipped = UserSkippedSerializer(many=True, read_only=True)


class UserSerializer(BaseModelSerializer, PasswordSerializerMixin):
    """User Serializer."""

    password = CharField(write_only=True, required=False, allow_blank=True)
    last_active = DateTimeField(
        read_only=True, source="userauth.updated_at", allow_null=True
    )
    # Annotated by AdminUserViewSet's queryset; absent on a fresh create.
    api_key_count = IntegerField(read_only=True, default=0, required=False)
    age_rating_metron = PrimaryKeyRelatedField(
        queryset=AgeRatingMetron.objects.all(),
        source="userauth.age_rating_metron",
        allow_null=True,
        required=False,
    )

    class Meta(BaseModelSerializer.Meta):
        """Specify Model."""

        model = User
        fields = (
            "pk",
            "username",
            "email",
            "password",
            "groups",
            "is_staff",
            "is_active",
            "last_active",
            "last_login",
            "date_joined",
            "age_rating_metron",
            "api_key_count",
        )
        read_only_fields = (
            "pk",
            "last_active",
            "last_login",
            "date_joined",
            "api_key_count",
        )
        extra_kwargs = {  # noqa: RUF012
            "email": {"required": False, "allow_blank": True},
        }

    class JSONAPIMeta:
        """JSON:API resource_name for the admin renderer."""

        resource_name = "users"

    @staticmethod
    def _apply_userauth(instance, userauth_data) -> None:
        """
        Apply nested :class:`UserAuth` fields with a single ``UPDATE``.

        :class:`UserAuth` rows are provisioned by the User ``post_save``
        signal in :mod:`codex.signals.django_signals` for every creation
        path (admin UI, ``createsuperuser``, fixtures), so the row is
        guaranteed to exist on update. ``filter().update()`` is one
        round trip vs ``get_or_create`` + ``save``.
        """
        if not userauth_data or "age_rating_metron" not in userauth_data:
            return
        UserAuth.objects.filter(user=instance).update(
            age_rating_metron=userauth_data["age_rating_metron"],
        )

    @override
    def update(self, instance, validated_data) -> Any:
        """Update with nested UserAuth."""
        userauth_data = validated_data.pop("userauth", {})
        self._apply_userauth(instance, userauth_data)
        return super().update(instance, validated_data)
