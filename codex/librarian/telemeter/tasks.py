"""Telemter tasks."""

from dataclasses import dataclass

from codex.librarian.clerk.tasks import ClerkTask


@dataclass
class TelemeterTask(ClerkTask):
    """Send telemetry."""
