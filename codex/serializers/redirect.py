"""Notification serializers."""

from rest_framework.fields import BooleanField, CharField, ChoiceField
from rest_framework.serializers import Serializer

from codex.serializers.fields.browser import OrderByField
from codex.serializers.fields.collection import BrowseCollectionField
from codex.serializers.route import RouteOutputSerializer, RouteSerializer


class ReaderRedirectSerializer(Serializer):
    """Reader 404 message."""

    reason = CharField(read_only=True)
    route = RouteSerializer(read_only=True)


class BrowserRedirectRouteSerializer(Serializer):
    """The vue route to go to."""

    name = CharField(read_only=True)
    params = RouteOutputSerializer(read_only=True)


class BrowserRedirectSettingsSerializer(Serializer):
    """The settings to go there with; an empty one is left out."""

    top_collection = BrowseCollectionField(read_only=True, required=False)
    # Not an OrderByField, as settings can have a blank one and this can't.
    order_by = ChoiceField(
        choices=OrderByField.class_choices, read_only=True, required=False
    )
    order_reverse = BooleanField(read_only=True, required=False)


class BrowserRedirectSerializer(Serializer):
    """A redirect to another browser route."""

    # Describes the body that SeeOtherRedirectError builds; it renders nothing.

    route = BrowserRedirectRouteSerializer(read_only=True)
    settings = BrowserRedirectSettingsSerializer(read_only=True)
    reason = CharField(read_only=True)
