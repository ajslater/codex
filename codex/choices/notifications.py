"""Notification messages."""

from enum import StrEnum


class Notifications(StrEnum):
    """Websocket Notifications."""

    ADMIN_FLAGS = "ADMIN_FLAGS_CHANGED"
    READ_STATE = "READ_STATE_CHANGED"
    COVERS = "COVERS_CHANGED"
    FAILED_IMPORTS = "FAILED_IMPORTS"
    GROUPS = "GROUPS_CHANGED"
    LIBRARY = "LIBRARY_CHANGED"
    LIBRARIAN_STATUS = "LIBRARIAN_STATUS"
    ONLINE_TAG_PROMPT = "ONLINE_TAG_PROMPT"
    ONLINE_TAG_SNAPSHOT = "ONLINE_TAG_SNAPSHOT"
    PENDING_DELETES = "PENDING_DELETES_CHANGED"
    READING_LISTS = "READING_LISTS_CHANGED"
    TAG_WRITE_ERRORS = "TAG_WRITE_ERRORS"
    USERS = "USERS_CHANGED"


class WebsocketMessages(StrEnum):
    """
    v4 typed WebSocket ``type`` values.

    Single source of truth for both the backend bridge map
    (:data:`codex.websockets.payloads.NOTIFICATION_TYPE_MAP`) and the
    frontend dispatch table (``frontend/src/api/v4/notify.js``), which
    imports the generated ``websocket-messages.json``. Member names are
    the JS keys; member values are the wire ``type`` strings.
    """

    ADMIN_FLAGS_CHANGED = "admin.flags.changed"
    READ_STATE_CHANGED = "read_state.changed"
    COVERS_CHANGED = "covers.changed"
    FAILED_IMPORTS_CHANGED = "failed-imports.changed"
    GROUPS_CHANGED = "groups.changed"
    LIBRARY_CHANGED = "library.changed"
    PENDING_DELETES_CHANGED = "pending-deletes.changed"
    READING_LISTS_CHANGED = "reading-lists.changed"
    TAG_SESSION_PROMPT = "tag-session.prompt"
    TAG_SESSION_SNAPSHOT = "tag-session.snapshot"
    TAG_WRITE_ERRORS_CHANGED = "tag-write.errors.changed"
    TASK_PROGRESS = "task.progress"
    USERS_CHANGED = "users.changed"
