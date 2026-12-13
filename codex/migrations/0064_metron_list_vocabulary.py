"""
Metron reading lists fetched before comicbox 5.9.2 take its vocabulary.

comicbox typed a core entry ``core-issue``, after Metron's "Core Issue"
label, and named the curator in full, lowercased: ``comic book reading
orders``. Since 5.9.2 they are ``core`` and the curator's code, ``cbro``.
A list is fetched again only when Metron says it changed, and a recombine
builds entries from the stored document, so the sources and entries an
older comicbox wrote are rewritten here the way a refetch would.

Reads historical models only, and nothing from the application.
"""

import re
from itertools import batched
from types import MappingProxyType

from django.db import migrations
from django.utils import timezone

_METRON_LIST = "metron_list"
_ENTRIES_KEY = "entries"
_SOURCES_KEY = "sources"
_ENTRY_TYPE_KEY = "entry_type"
_CURATOR_KEY = "curator"
_OLD_CORE = "core-issue"
_CORE = "core"
# comicbox 5.9.2's CURATORS: the codes and full names Metron attributes to.
_CURATORS = MappingProxyType(
    {
        "cbro": "Comic Book Reading Orders",
        "cmro": "Complete Marvel Reading Orders",
        "cbh": "Comic Book Herald",
        "cbt": "Comic Book Treasury",
        "mg": "Marvel Guides",
        "htlc": "How To Love Comics",
        "locg": "League of ComicGeeks",
        "other": "Other sources",
    }
)
_NON_ALPHANUM_RE = re.compile(r"[^a-z0-9]+")
# A source row carries its whole document.
_SOURCE_BATCH = 50
_ENTRY_BATCH = 1000


def _fold(name: str) -> str:
    return _NON_ALPHANUM_RE.sub("", name.lower())


_CURATOR_CODES = MappingProxyType(
    {
        **{_fold(full_name): code for code, full_name in _CURATORS.items()},
        **{code: code for code in _CURATORS},
    }
)


def _curator_code(name):
    """Return a known curator's code; keep any other name as given."""
    return _CURATOR_CODES.get(_fold(name), name) if isinstance(name, str) else name


def _entry_type(value):
    return _CORE if value == _OLD_CORE else value


def _recode(mapping, key: str, recode) -> bool:
    """Recode one value of a stored mapping in place; say if it changed."""
    if not isinstance(mapping, dict) or key not in mapping:
        return False
    old = mapping[key]
    mapping[key] = recode(old)
    return mapping[key] != old


def _recode_document(document) -> bool:
    """Recode a stored list's entry types and curator; say if any changed."""
    if not isinstance(document, dict):
        return False
    # Every row is recoded: a generator in any() would stop at the first.
    changed = [
        _recode(entry, _ENTRY_TYPE_KEY, _entry_type)
        for entry in document.get(_ENTRIES_KEY) or ()
    ]
    changed += [
        _recode(source, _CURATOR_KEY, _curator_code)
        for source in document.get(_SOURCES_KEY) or ()
    ]
    return any(changed)


def _recode_source(source) -> bool:
    """Recode a source's curator and its document; say if either changed."""
    old = source.attribution_source
    source.attribution_source = _curator_code(old)
    changed = _recode_document(source.document)
    return changed or source.attribution_source != old


def _recode_sources(apps, now) -> None:
    source_model = apps.get_model("codex", "readinglistsource")
    fields = ("attribution_source", "document")
    sources = source_model.objects.filter(kind=_METRON_LIST).only(*fields)
    for batch in batched(sources.iterator(chunk_size=_SOURCE_BATCH), _SOURCE_BATCH):
        changed = [source for source in batch if _recode_source(source)]
        for source in changed:
            source.updated_at = now
        source_model.objects.bulk_update(changed, (*fields, "updated_at"))


def _recode_entries(apps, now) -> None:
    """Retype the entries of any list, a combined one's included."""
    entry_model = apps.get_model("codex", "readinglistentry")
    fields = ("entry_type", "reference")
    entries = entry_model.objects.filter(entry_type=_OLD_CORE).only(*fields)
    # Each retyped row leaves the filter, so the first batch is always new.
    while batch := list(entries[:_ENTRY_BATCH]):
        for entry in batch:
            entry.entry_type = _CORE
            _recode(entry.reference, _ENTRY_TYPE_KEY, _entry_type)
            entry.updated_at = now
        entry_model.objects.bulk_update(batch, (*fields, "updated_at"))


def metron_list_vocabulary(apps, _schema_editor) -> None:
    """Respell what an older comicbox stored of Metron's reading lists."""
    now = timezone.now()
    _recode_sources(apps, now)
    _recode_entries(apps, now)


class Migration(migrations.Migration):
    """Respell stored Metron reading lists."""

    dependencies = [("codex", "0063_half_issue_numbers")]

    operations = [
        migrations.RunPython(metron_list_vocabulary, migrations.RunPython.noop),
    ]
