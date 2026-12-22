"""
Everything the schema gained after v2.8.8, as one migration.

v2.8.8 shipped through 0065, so nothing here has reached a release. The three
migrations written since are folded together: an upgrading install applies one
migration instead of a chain of three.

In order:

- **A folder's reader settings are deleted with the folder.**
  ``SettingsReader.folder`` was ``SET_NULL``, so a folder delete turned its
  reader rows into global-scope rows: a collision with the owner's global row
  that failed the delete, or a silent new global row. ``on_delete`` is
  enforced by Django, not SQLite, so the schema does not change.
- **Bookmarks become read states.** A ``Bookmark`` row was a reader's position
  in a comic: the page and whether they finished it. It is renamed
  ``ReadState``, with its table, constraints and indexes, and the read state
  filter columns of saved views and site defaults are renamed to match. The
  stored "Last Read" sort key and table column ``bookmark_updated_at`` becomes
  ``last_read_at`` wherever browser settings keep one. Nothing changes
  meaning.
- **Choice lists** for the librarian statuses (JRB relabelled Cleanup Orphan
  Read States) and the renamed sort key.
- **Page bookmarks.** A ``Bookmark`` is now one user's mark on one page of a
  comic, with an optional name. Its table takes the name ``codex_bookmark``,
  which the read state table had until the step before moved that table and
  its indexes off their old names. It starts empty.

The reverse drops the page bookmarks, which the old schema has nowhere to
keep. Everything else comes back exactly.
"""

from importlib import import_module

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
from django.db.migrations.operations.models import RenameIndex

import codex.models.fields

_POST_V2_6_0 = import_module("codex.migrations.0060_post_v2_6_0_schema")
_rename_sort_key = _POST_V2_6_0._rename_sort_key  # noqa: SLF001

_OLD_SORT_KEY = "bookmark_updated_at"
_NEW_SORT_KEY = "last_read_at"


def _forward_sort_key(apps, _schema_editor) -> None:
    """Rename the Last Read sort key and table column."""
    _rename_sort_key(apps, _OLD_SORT_KEY, _NEW_SORT_KEY)


def _reverse_sort_key(apps, _schema_editor) -> None:
    """Restore the old Last Read sort key and table column."""
    _rename_sort_key(apps, _NEW_SORT_KEY, _OLD_SORT_KEY)


# Django names a field's own index after its table, and RenameModel leaves the
# old names on the renamed table. The new ``codex_bookmark`` table would then
# make the same names and fail, so they move first, to the ones a fresh install
# makes. SQLite cannot rename an index: each is dropped and created again.
_TABLE = "codex_readstate"
_FIELD_INDEXES = (
    ("user_id", "codex_bookmark_user_id_b8a826b6", "codex_readstate_user_id_6df58c96"),
    (
        "session_id",
        "codex_bookmark_session_id_8bfedce6",
        "codex_readstate_session_id_43d5251c",
    ),
    (
        "comic_id",
        "codex_bookmark_comic_id_5e27c7aa",
        "codex_readstate_comic_id_cdeecbe4",
    ),
    ("page", "codex_bookmark_page_2b6bb903", "codex_readstate_page_d4cb4ed4"),
    (
        "finished",
        "codex_bookmark_finished_360736bc",
        "codex_readstate_finished_8ec4c649",
    ),
)


def _rename_indexes_sql(*, forward: bool) -> list[str]:
    """Drop each field index under one name and create it under the other."""
    statements = []
    for column, old_name, new_name in _FIELD_INDEXES:
        drop, create = (old_name, new_name) if forward else (new_name, old_name)
        statements += [
            f'DROP INDEX IF EXISTS "{drop}"',
            f'CREATE INDEX IF NOT EXISTS "{create}" ON "{_TABLE}" ("{column}")',
        ]
    return statements


class Migration(migrations.Migration):
    """Reader settings cascade, ReadState and page bookmarks, in one step."""

    dependencies = [
        ("codex", "0065_settingsbrowser_opds_start"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AlterField(
            model_name="settingsreader",
            name="folder",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                to="codex.folder",
            ),
        ),
        migrations.RenameModel("Bookmark", "ReadState"),
        # Partial unique constraints are plain indexes on SQLite, so these
        # four operations rebuild no table.
        migrations.RemoveConstraint(
            model_name="readstate", name="unique_bookmark_user_comic"
        ),
        migrations.RemoveConstraint(
            model_name="readstate", name="unique_bookmark_session_comic"
        ),
        migrations.AddConstraint(
            model_name="readstate",
            constraint=models.UniqueConstraint(
                condition=models.Q(("user__isnull", False)),
                fields=("user", "comic"),
                name="unique_readstate_user_comic",
            ),
        ),
        migrations.AddConstraint(
            model_name="readstate",
            constraint=models.UniqueConstraint(
                condition=models.Q(("session__isnull", False)),
                fields=("session", "comic"),
                name="unique_readstate_session_comic",
            ),
        ),
        RenameIndex(
            model_name="readstate",
            new_name="readstate_comic_user",
            old_name="bookmark_comic_user",
        ),
        RenameIndex(
            model_name="readstate",
            new_name="readstate_comic_session",
            old_name="bookmark_comic_session",
        ),
        migrations.RunSQL(
            _rename_indexes_sql(forward=True), _rename_indexes_sql(forward=False)
        ),
        migrations.RenameField(
            model_name="settingsbrowserfilters",
            old_name="bookmark",
            new_name="read_state",
        ),
        migrations.RenameField(
            model_name="settingsdefaults",
            old_name="bookmark",
            new_name="read_state",
        ),
        migrations.RunPython(_forward_sort_key, _reverse_sort_key),
        # Choice lists: the JRB status title and the renamed sort key.
        migrations.AlterField(
            model_name="librarianstatus",
            name="status_type",
            field=models.CharField(
                choices=[
                    ("CCC", "Create Covers"),
                    ("CFO", "Find Orphan Covers"),
                    ("CRC", "Remove Covers"),
                    ("IAT", "Aggregate Tags From Comics"),
                    ("ICC", "Create Comics"),
                    ("ICT", "Create Tags"),
                    ("ICV", "Create Custom Covers"),
                    ("IFC", "Mark Failed Failed Imports"),
                    ("IFD", "Clean Up Failed Imports"),
                    ("IFQ", "Query Failed Imports"),
                    ("IFU", "Update Failed Imports"),
                    ("IGU", "Update Timestamps For Browser Collections"),
                    ("ILT", "Link Tags"),
                    ("ILV", "Link Custom Covers"),
                    ("IMC", "Move Comics"),
                    ("IMF", "Move Folders"),
                    ("IMV", "Move Custom Covers"),
                    ("IQC", "Query Comics"),
                    ("IQL", "Query Tag Links"),
                    ("IQT", "Query Missing Tags"),
                    ("IQV", "Query Missing Custom Covers"),
                    ("IRC", "Remove Comics"),
                    ("IRF", "Remove Folders"),
                    ("IRT", "Read Tags From Comics"),
                    ("IRV", "Remove Custom Covers"),
                    ("ISC", "Create Search Index Entries"),
                    ("ISU", "Update Search Index Entries"),
                    ("IUC", "Update Comics"),
                    ("IUF", "Update Folders"),
                    ("IUT", "Update Tags"),
                    ("IUV", "Update Custom Covers"),
                    ("JAF", "Adopt Orphan Folders"),
                    ("JAS", "Cleanup Orphan Settings"),
                    ("JCT", "Cleanup Orphan Tags"),
                    ("JCU", "Update Codex Server Software"),
                    ("JDB", "Backup Database"),
                    ("JDO", "Optimize Database"),
                    ("JDU", "Snapshot User Data Sidecar"),
                    ("JFR", "Repair Comic Folder Relations"),
                    ("JID", "Check Integrity Of Entire Database"),
                    ("JIF", "Check Integrity Of Database Foreign Keys"),
                    ("JIS", "Check Integrity Of Full Text Virtual Table"),
                    ("JKH", "Hash Comics For Koreader Sync"),
                    ("JLV", "Check Codex Latest Version"),
                    ("JRB", "Cleanup Orphan Read States"),
                    ("JRP", "Reap Expired Missing Comics And Folders"),
                    ("JRS", "Cleanup Old Sessions"),
                    ("JRV", "Cleanup Orphan Covers"),
                    ("JSR", "Rebuild Full Text Search Virtual Table"),
                    ("JTG", "Cleanup Stale Online Tagging State"),
                    ("OTG", "Look Up Online Tags"),
                    ("OTP", "Await Prompts Pending"),
                    ("RCR", "Restart Codex Server"),
                    ("RCS", "Stop Codex Server"),
                    ("RLF", "Fetch Reading Lists"),
                    ("RLI", "Import Reading Lists"),
                    ("RLL", "Sync Collections In Reading Lists"),
                    ("RLM", "Match Reading List Issues"),
                    ("RLS", "Sync Reading Lists From Tags"),
                    ("SIO", "Optimize Search Virtual Table"),
                    ("SIR", "Clean Orphan Search Entries"),
                    ("SIX", "Clear Full Text Search Table"),
                    ("SSC", "Sync New Search Entries"),
                    ("SSU", "Sync Old Search Entries"),
                    ("TWR", "Write Comic Tags"),
                    ("WPO", "Poll Library"),
                    ("WRS", "Restart File Watcher"),
                ],
                db_index=True,
                max_length=3,
            ),
        ),
        migrations.AlterField(
            model_name="settingsbrowser",
            name="order_by",
            field=models.CharField(
                choices=[
                    ("created_at", "Added Time"),
                    ("age_rating", "Age Rating"),
                    ("characters", "Characters"),
                    ("child_count", "Child Count"),
                    ("community_rating", "Community Rating"),
                    ("country", "Country"),
                    ("credits", "Credits"),
                    ("day", "Day"),
                    ("filename", "Filename"),
                    ("size", "File Size"),
                    ("file_type", "File Type"),
                    ("original_format", "Format"),
                    ("genres", "Genres"),
                    ("identifiers", "Identifiers"),
                    ("imprint_name", "Imprint"),
                    ("issue", "Issue"),
                    ("language", "Language"),
                    ("last_read_at", "Last Read"),
                    ("locations", "Locations"),
                    ("main_character", "Main Character"),
                    ("main_team", "Main Team"),
                    ("metadata_mtime", "Tags Updated"),
                    ("month", "Month"),
                    ("monochrome", "Monochrome"),
                    ("sort_name", "Name"),
                    ("page_count", "Page Count"),
                    ("publisher_name", "Publisher"),
                    ("date", "Publish Date"),
                    ("reading_direction", "Reading Direction"),
                    ("reprints", "Reprints"),
                    ("scan_info", "Scan Info"),
                    ("search_score", "Search Score"),
                    ("series_name", "Series"),
                    ("series_groups", "Series Groups"),
                    ("stories", "Stories"),
                    ("story_arc_number", "Reading Order"),
                    ("reading_lists", "Reading Lists"),
                    ("tags", "Tags"),
                    ("tagger", "Tagger"),
                    ("teams", "Teams"),
                    ("universes", "Universes"),
                    ("updated_at", "Updated Time"),
                    ("volume_name", "Volume"),
                    ("year", "Year"),
                ],
                default="",
                max_length=32,
            ),
        ),
        migrations.AlterField(
            model_name="settingsdefaults",
            name="order_by",
            field=models.CharField(
                blank=True,
                choices=[
                    ("", "Automatic"),
                    ("created_at", "Added Time"),
                    ("age_rating", "Age Rating"),
                    ("characters", "Characters"),
                    ("child_count", "Child Count"),
                    ("community_rating", "Community Rating"),
                    ("country", "Country"),
                    ("credits", "Credits"),
                    ("day", "Day"),
                    ("filename", "Filename"),
                    ("size", "File Size"),
                    ("file_type", "File Type"),
                    ("original_format", "Format"),
                    ("genres", "Genres"),
                    ("identifiers", "Identifiers"),
                    ("imprint_name", "Imprint"),
                    ("issue", "Issue"),
                    ("language", "Language"),
                    ("last_read_at", "Last Read"),
                    ("locations", "Locations"),
                    ("main_character", "Main Character"),
                    ("main_team", "Main Team"),
                    ("metadata_mtime", "Tags Updated"),
                    ("month", "Month"),
                    ("monochrome", "Monochrome"),
                    ("sort_name", "Name"),
                    ("page_count", "Page Count"),
                    ("publisher_name", "Publisher"),
                    ("date", "Publish Date"),
                    ("reading_direction", "Reading Direction"),
                    ("reprints", "Reprints"),
                    ("scan_info", "Scan Info"),
                    ("series_name", "Series"),
                    ("series_groups", "Series Groups"),
                    ("stories", "Stories"),
                    ("reading_lists", "Reading Lists"),
                    ("tags", "Tags"),
                    ("tagger", "Tagger"),
                    ("teams", "Teams"),
                    ("universes", "Universes"),
                    ("updated_at", "Updated Time"),
                    ("volume_name", "Volume"),
                    ("year", "Year"),
                ],
                default="",
                max_length=32,
            ),
        ),
        migrations.CreateModel(
            name="Bookmark",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("page", models.PositiveSmallIntegerField()),
                (
                    "name",
                    codex.models.fields.CleaningCharField(
                        blank=True, default="", max_length=64
                    ),
                ),
                (
                    "comic",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE, to="codex.comic"
                    ),
                ),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "get_latest_by": "updated_at",
                "abstract": False,
                "constraints": [
                    models.UniqueConstraint(
                        fields=("user", "comic", "page"),
                        name="unique_bookmark_user_comic_page",
                    ),
                ],
            },
        ),
    ]
