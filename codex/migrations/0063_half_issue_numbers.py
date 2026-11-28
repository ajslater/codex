"""
Half issues imported before comicbox 5.8.0 become .5.

comicbox read ``1/2`` as number 1 with suffix ``/2``, ``½`` as no number
with suffix ``½``, and ``5 1/2`` as number 5 with suffix ``1/2``. Since
5.8.0 a half in the number position is .5, but an unchanged comic is never
read again, so the rows it wrote are renumbered here the way a re-import
would. ``01/2`` was stored like ``1/2`` and is renumbered with it; comicbox
alone would leave it 1.

Reads historical models only, and nothing from the application.
"""

import re
from decimal import Decimal
from itertools import batched

from django.db import migrations
from django.db.models import Q
from django.utils import timezone

_HALF = Decimal("0.5")
# What followed the number: a half, then the real suffix. Not "1/2/3" or
# "1/23", which are other fractions.
_HALF_SUFFIX_RE = re.compile(r"^(?:½|1/2(?![/\d]))\s*(.*)$", re.DOTALL)
# "1/2" itself: the 1 was read as the number.
_SLASH_SUFFIX_RE = re.compile(r"^/2(?![/\d])\s*(.*)$", re.DOTALL)
# "½" and "-½" alone had no number at all.
_BARE_HALF_RE = re.compile(r"^(-?)½\s*(.*)$", re.DOTALL)
_SUFFIX_STARTS = ("/2", "½", "1/2", "-½")
_BATCH = 1000
_PAIRS = (
    ("issue_number", "issue_suffix"),
    ("alternative_issue_number", "alternative_issue_suffix"),
)


def _renumbered(number: Decimal | None, suffix: str) -> tuple[Decimal, str] | None:
    """Return a half issue's number and suffix, or None if it is not one."""
    if number is None:
        if match := _BARE_HALF_RE.match(suffix):
            return (-_HALF if match[1] else _HALF), match[2]
        return None
    if abs(number) == 1 and (match := _SLASH_SUFFIX_RE.match(suffix)):
        return number * _HALF, match[1]
    if number % 1 == 0 and (match := _HALF_SUFFIX_RE.match(suffix)):
        return number + (-_HALF if number < 0 else _HALF), match[1]
    return None


def _renumber(comic) -> bool:
    """Renumber a comic's issue and alternative issue; say if either changed."""
    changed = False
    for number_field, suffix_field in _PAIRS:
        half = _renumbered(getattr(comic, number_field), getattr(comic, suffix_field))
        if half is not None:
            setattr(comic, number_field, half[0])
            setattr(comic, suffix_field, half[1])
            changed = True
    return changed


def half_issue_numbers(apps, _schema_editor) -> None:
    """Renumber the half issues an older comicbox split at the slash."""
    comic_model = apps.get_model("codex", "comic")
    candidates = Q()
    for _, suffix_field in _PAIRS:
        for start in _SUFFIX_STARTS:
            candidates |= Q(**{f"{suffix_field}__startswith": start})
    fields = tuple(field for pair in _PAIRS for field in pair)
    comics = comic_model.objects.filter(candidates).only(*fields)
    now = timezone.now()
    for batch in batched(comics.iterator(chunk_size=_BATCH), _BATCH):
        changed = [comic for comic in batch if _renumber(comic)]
        for comic in changed:
            comic.updated_at = now
        comic_model.objects.bulk_update(changed, (*fields, "updated_at"))


class Migration(migrations.Migration):
    """Renumber half issues."""

    dependencies = [("codex", "0062_volume_start_year_and_suggested_comic")]

    operations = [
        migrations.RunPython(half_issue_numbers, migrations.RunPython.noop),
    ]
