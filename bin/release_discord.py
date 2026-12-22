#!/usr/bin/env python3
"""
Build the Discord webhook message that announces a release.

bin/release-tag.sh announce runs this and posts what it prints. The message is
one embed: its title names the project and the release and links to the
GitHub Release, and its description is the version's NEWS.md section, made to
read well in Discord:

- Discord breaks a line at every newline, so the hard-wrapped lines of a
  paragraph, bullet or quote are joined. Code fences are left alone.
- A GitHub callout marker such as > [!WARNING] becomes a bold label.
- A section too long for an embed is cut after its last whole line that fits
  and ends with a link to the full release notes.

allowed_mentions parses nothing, so no @name or @everyone in the notes pings.

Standard library only, like release_info.py. Content errors exit 2.
"""

from __future__ import annotations

import json
import os
import re
import sys
from argparse import ArgumentParser, RawDescriptionHelpFormatter
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Sequence

# Discord's limits, counted in UTF-16 code units as Discord counts them.
TITLE_LIMIT: Final = 256
DESCRIPTION_LIMIT: Final = 4096
EMBED_COLOR: Final = 0xD97700
FULL_NOTES: Final = "[Full release notes]({url})"
ELLIPSIS: Final = "…"
QUOTE_PREFIX: Final = "> "
FENCE_PREFIX: Final = "```"
CALLOUTS: Final = MappingProxyType(
    {
        "NOTE": "ℹ️ **Note**",  # noqa: RUF001
        "TIP": "💡 **Tip**",
        "IMPORTANT": "❗ **Important**",
        "WARNING": "⚠️ **Warning**",
        "CAUTION": "🛑 **Caution**",
    }
)
CALLOUT_RE: Final = re.compile(r"\s*\[!(\w+)\]\s*")
HEADING_RE: Final = re.compile(r"\s{0,3}#{1,6}(?:\s|$)")
BULLET_RE: Final = re.compile(r"\s*(?:[-*+]|\d+[.)])(?:\s|$)")
EXIT_CONTENT_ERROR: Final = 2


def discord_length(text: str) -> int:
    """Return the length Discord counts: an emoji can count as two."""
    return len(text.encode("utf-16-le")) // 2


def clip(text: str, limit: int) -> str:
    """Return the text, cut and ended with an ellipsis if it is over the limit."""
    if discord_length(text) <= limit:
        return text
    while discord_length(text + ELLIPSIS) > limit:
        text = text[:-1]
    return text.rstrip() + ELLIPSIS


def heading(text: str) -> str:
    """
    Return a NEWS heading line the way the embed shows it.

    Discord renders # to ### headings. Should an embed show them as plain text
    instead, return a bold label here: f"**{text.lstrip('# ')}**".
    """
    return text.strip()


def split_quote(line: str) -> tuple[int, str]:
    """Return the line's blockquote depth and its text inside the markers."""
    depth = 0
    text = line
    while (unindented := text.lstrip(" ")).startswith(">"):
        depth += 1
        text = unindented[1:].removeprefix(" ")
    return depth, text


def callout_label(text: str) -> str | None:
    """Return the bold label for a [!WARNING] style marker, or None."""
    match = CALLOUT_RE.fullmatch(text)
    return CALLOUTS.get(match.group(1).upper()) if match else None


class _Writer:
    """Joins hard-wrapped Markdown lines into the lines Discord should break at."""

    def __init__(self) -> None:
        self.lines: list[str] = []
        # The quote depth of the last line, while the next may continue it.
        self.joinable: int | None = None
        self.in_fence = False
        self.after_label = False

    def _start(self, depth: int, text: str, *, joinable: bool) -> None:
        self.lines.append(QUOTE_PREFIX * depth + text)
        self.joinable = depth if joinable else None

    def _verbatim(self, line: str) -> None:
        if line.lstrip().startswith(FENCE_PREFIX):
            self.in_fence = not self.in_fence
        self.lines.append(line)
        self.joinable = None

    def add(self, line: str) -> None:
        """Add one line of the NEWS section."""
        if self.in_fence or line.lstrip().startswith(FENCE_PREFIX):
            self._verbatim(line)
            return
        depth, text = split_quote(line)
        after_label, self.after_label = self.after_label, False
        if text.strip():
            self._text(depth, text)
        elif not (after_label and depth):
            # Only the bare > that follows a callout marker is dropped.
            self._start(depth, "", joinable=False)

    def _text(self, depth: int, text: str) -> None:
        label = callout_label(text) if depth else None
        if label:
            self._start(depth, label, joinable=False)
            self.after_label = True
        elif HEADING_RE.match(text):
            self._start(depth, heading(text), joinable=False)
        elif self.joinable == depth and not BULLET_RE.match(text):
            self.lines[-1] = f"{self.lines[-1].rstrip()} {text.strip()}"
        else:
            self._start(depth, text.rstrip(), joinable=True)


def to_discord(notes: str) -> str:
    """Rewrite a NEWS section's Markdown for a Discord embed."""
    writer = _Writer()
    for line in notes.splitlines():
        writer.add(line)
    return "\n".join(writer.lines).strip()


def fit(description: str, url: str) -> str:
    """Cut a description over the limit after a whole line and link the rest."""
    if discord_length(description) <= DESCRIPTION_LIMIT:
        return description
    tail = "\n\n" + FULL_NOTES.format(url=url)
    budget = DESCRIPTION_LIMIT - discord_length(tail)
    kept: list[str] = []
    used = -1  # The first line has no newline before it.
    for line in description.split("\n"):
        used += discord_length(line) + 1
        if used > budget:
            break
        kept.append(line)
    return "\n".join(kept).rstrip() + tail


def build_payload(name: str, title: str, url: str, notes: str) -> dict[str, object]:
    """Return the webhook message announcing the release."""
    embed = {
        "title": clip(f"{name} {title}" if name else title, TITLE_LIMIT),
        "url": url,
        "description": fit(to_discord(notes), url),
        "color": EMBED_COLOR,
    }
    return {"embeds": [embed], "allowed_mentions": {"parse": []}}


def _error(message: str) -> None:
    prefix = "::error::" if os.environ.get("GITHUB_ACTIONS") == "true" else "ERROR: "
    sys.stderr.write(f"{prefix}{message}\n")


def build_parser() -> ArgumentParser:
    """Build the command line parser."""
    parser = ArgumentParser(
        description=__doc__, formatter_class=RawDescriptionHelpFormatter
    )
    parser.add_argument("--name", required=True, help="the project name")
    parser.add_argument("--title", required=True, help="the release title")
    parser.add_argument("--url", required=True, help="the GitHub Release URL")
    parser.add_argument(
        "--notes-file", type=Path, required=True, help="the NEWS.md section"
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Print the webhook JSON and return the exit status."""
    args = build_parser().parse_args(argv)
    try:
        notes = args.notes_file.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        _error(str(exc))
        return EXIT_CONTENT_ERROR
    payload = build_payload(args.name, args.title, args.url, notes)
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    # Bytes, so the emoji survive whatever encoding the locale gives stdout.
    sys.stdout.buffer.write(text.encode("utf-8"))
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
