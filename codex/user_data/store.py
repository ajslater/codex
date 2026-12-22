"""
Sidecar SQLite store.

A thread-local, lazily-opened SQLite connection to one sidecar database.
A snapshot fills an in-memory store and writes it out as a dated,
compressed SQL dump (:func:`codex.user_data.dump.snapshot_sidecar`); a
restore opens the backup it reads as a file. ``schema.sql`` is applied on
open, so an older backup gains the tables and columns it lacks, empty.

The store raises on I/O errors. The dump logs a row that fails and skips
it; see :mod:`codex.user_data.dump`.
"""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, Self

from loguru import logger

if TYPE_CHECKING:
    from collections.abc import Generator, Iterable, Mapping
    from contextlib import AbstractContextManager

# 2: shelves and shelf_items replace favorites; settings_filters.shelves
# replaces settings_filters.favorite.
# 3: api_keys, as hashes.
# 4: an ``arcs`` identifier names a reading list, ``[name, uuid]``;
# settings_filters.reading_lists, as uuids.
# 5: reading_lists, reading_list_sources, reading_list_entries and
# reading_list_series_mappings; settings_browser.show_missing_issues;
# settings_filters.story_arcs folds into reading_lists.
# 6: shelves fold into reading lists: no shelves or shelf_items table; a
# source of kind ``collection`` names its item by identity, with its
# ``collection`` and ``position``; live entries are not dumped;
# settings_filters.reading_list_kind is a JSON list of kinds, like the
# other filter columns (a development build wrote one bare kind);
# settings_filters.match_all is a JSON list of filter names.
# 7: settings_browser.opds_start.
# 8: settings_reader.
# 9: bookmarks → read_states; settings_filters.bookmark and
# settings_defaults.bookmark → read_state.
# 10: page_bookmarks.
#
# A record only: each layout a sidecar is written with stamps a row, and
# nothing reads them. A restore decides what a backup holds from its own
# tables and columns, so a backup of any version restores what it has.
SCHEMA_VERSION: Final[int] = 10
_SCHEMA_PATH: Final[Path] = Path(__file__).with_name("schema.sql")

# Matches main DB pragmas. ``foreign_keys=OFF`` is deliberate: the
# sidecar holds *denormalized* mirrors keyed on stable identifiers, so
# enforcing FKs against a non-existent main DB during restore would be
# wrong.
_PRAGMAS: Final[tuple[str, ...]] = (
    "PRAGMA journal_mode=WAL",
    "PRAGMA synchronous=NORMAL",
    "PRAGMA foreign_keys=OFF",
    "PRAGMA busy_timeout=5000",
)

_IS_EMPTY_TABLES_SQL: Final[str] = """\
SELECT name FROM sqlite_master
WHERE type='table' AND name NOT LIKE 'sqlite_%' AND name != 'schema_version'
"""
_TABLE_NAMES_SQL: Final[str] = """\
SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'
"""


def _add_column_clause(column: sqlite3.Row) -> str:
    """Render one ``PRAGMA table_info`` row as an ADD COLUMN clause."""
    clause = f"{column['name']} {column['type']}"
    if column["notnull"]:
        clause += " NOT NULL"
    if column["dflt_value"] is not None:
        clause += f" DEFAULT {column['dflt_value']}"
    return clause


@contextmanager
def _transaction(conn: sqlite3.Connection) -> Generator[sqlite3.Connection]:
    """
    Run the block as one explicit transaction on an autocommit connection.

    An ``autocommit=True`` connection never opens a transaction on its
    own and its ``with conn:`` context manager does nothing, so issue
    BEGIN / COMMIT / ROLLBACK directly. SQLite already rolls back on some
    errors (e.g. SQLITE_FULL), hence the ``in_transaction`` check.
    """
    conn.execute("BEGIN")
    try:
        yield conn
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise


class SidecarStore:
    """Per-process sidecar SQLite store with thread-local connections."""

    def __init__(self, path: Path) -> None:
        """Bind the store to a sidecar file path. The file is not opened yet."""
        self._path = path
        # ``:memory:`` builds a throwaway snapshot we serialize to a
        # compressed dump (see ``dump.snapshot_sidecar``) — no file is touched.
        self._is_memory = str(path) == ":memory:"
        self._local = threading.local()
        # ``_schema_lock`` guards first-time DDL across threads in a
        # single process. SQLite handles cross-process concurrency via
        # WAL + busy_timeout.
        self._schema_lock = threading.Lock()
        self._schema_applied = False
        # The columns this store added to an older file, by table.
        self._added_columns: dict[str, frozenset[str]] = {}

    @classmethod
    def in_memory(cls) -> Self:
        """Build an ephemeral in-memory store (used to stage a dump snapshot)."""
        return cls(Path(":memory:"))

    @property
    def path(self) -> Path:
        """Sidecar file path."""
        return self._path

    def _open_connection(self) -> sqlite3.Connection:
        """Open a new connection for the current thread."""
        if self._is_memory:
            # A fresh anonymous in-memory DB; thread-local caching keeps the
            # single dump thread on this same connection so ``iterdump`` sees
            # the rows it just wrote.
            database = ":memory:"
        else:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            database = self._path
        # ``autocommit=True``: every statement commits on its own and
        # sqlite3 never opens a transaction implicitly; multi-statement
        # writes that must be atomic use ``transaction()``. Not
        # ``autocommit=False``: this long-lived, thread-local connection
        # also reads outside any block, and a permanently open
        # transaction would pin a WAL snapshot.
        conn = sqlite3.connect(
            database,
            autocommit=True,
            timeout=5.0,
            check_same_thread=True,
        )
        conn.row_factory = sqlite3.Row
        for pragma in _PRAGMAS:
            conn.execute(pragma)
        return conn

    @staticmethod
    def _reconcile_columns(
        conn: sqlite3.Connection, ddl: str
    ) -> dict[str, frozenset[str]]:
        """
        Add columns a release introduced to a sidecar that predates them.

        ``schema.sql`` is entirely ``CREATE TABLE IF NOT EXISTS``, so
        re-running it against an existing file adds nothing and every
        later upsert naming a new column fails with "no such column".
        The wanted columns are read back out of a throwaway database
        built from the current schema so they derive from the schema
        file instead of a hand-kept list that would rot the same way.
        Returns the columns added, by table.
        """
        added: dict[str, set[str]] = {}
        reference = sqlite3.connect(":memory:")
        reference.row_factory = sqlite3.Row
        try:
            reference.executescript(ddl)
            for table_row in reference.execute(_TABLE_NAMES_SQL).fetchall():
                table = table_row["name"]
                # PRAGMA takes no bind parameters; the table names come
                # from the schema file, not from user input.
                have = {
                    column["name"]
                    for column in conn.execute(f"PRAGMA table_info({table})")
                }
                for column in reference.execute(f"PRAGMA table_info({table})"):
                    if column["name"] in have:
                        continue
                    clause = _add_column_clause(column)
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {clause}")
                    added.setdefault(table, set()).add(column["name"])
                    logger.info(f"Sidecar schema: added {table}.{column['name']}")
        finally:
            reference.close()
        return {table: frozenset(names) for table, names in added.items()}

    def _ensure_schema(self, conn: sqlite3.Connection) -> None:
        """Apply ``schema.sql`` and stamp the version row once per process."""
        if self._schema_applied:
            return
        with self._schema_lock:
            if self._schema_applied:
                return
            ddl = _SCHEMA_PATH.read_text(encoding="utf-8")
            # Not ``self.transaction()``: it would re-enter ``_schema_lock``.
            with _transaction(conn):
                conn.executescript(ddl)
                if not self._is_memory:
                    self._added_columns = self._reconcile_columns(conn, ddl)
                conn.execute(
                    "INSERT OR IGNORE INTO schema_version (version) VALUES (?)",
                    (SCHEMA_VERSION,),
                )
            self._schema_applied = True

    def connection(self) -> sqlite3.Connection:
        """Return the current thread's connection, opening it lazily."""
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = self._open_connection()
            self._local.conn = conn
        self._ensure_schema(conn)
        return conn

    def transaction(self) -> AbstractContextManager[sqlite3.Connection]:
        """Run a ``with`` block as one transaction on this thread's connection."""
        return _transaction(self.connection())

    def close(self) -> None:
        """Close the current thread's connection if open."""
        conn = getattr(self._local, "conn", None)
        if conn is not None:
            conn.close()
            self._local.conn = None

    def upsert(
        self,
        table: str,
        key_columns: Iterable[str],
        data: Mapping[str, Any],
    ) -> None:
        """
        Insert or replace a row.

        ``key_columns`` names the primary-key columns (used to build the
        ``ON CONFLICT`` target). ``data`` includes both key and non-key
        columns. All columns in ``data`` are written; missing columns keep
        their schema defaults on insert, or their existing values on
        update (via ``ON CONFLICT ... DO UPDATE SET``).
        """
        columns = tuple(data.keys())
        if not columns:
            msg = f"upsert into {table} with no columns"
            raise ValueError(msg)
        key_tuple = tuple(key_columns)
        non_key = tuple(c for c in columns if c not in key_tuple)
        placeholders = ", ".join("?" for _ in columns)
        col_list = ", ".join(columns)
        if non_key:
            set_clause = ", ".join(f"{c}=excluded.{c}" for c in non_key)
            conflict_clause = (
                f" ON CONFLICT ({', '.join(key_tuple)}) DO UPDATE SET {set_clause}"
            )
        else:
            conflict_clause = f" ON CONFLICT ({', '.join(key_tuple)}) DO NOTHING"
        # Table and column names come from the sidecar's own schema, not
        # user input — interpolation is safe. Values go through positional
        # binding below.
        sql = (
            f"INSERT INTO {table} ({col_list}) VALUES ({placeholders}){conflict_clause}"  # noqa: S608
        )
        self.connection().execute(sql, tuple(data[c] for c in columns))

    def delete(self, table: str, where: Mapping[str, Any]) -> None:
        """Delete rows from ``table`` matching every column in ``where``."""
        if not where:
            msg = f"delete with empty where clause: {table!r}"
            raise ValueError(msg)
        clause = " AND ".join(f"{c}=?" for c in where)
        # Table/column names are sidecar-schema-owned; values are bound.
        sql = f"DELETE FROM {table} WHERE {clause}"  # noqa: S608
        self.connection().execute(sql, tuple(where.values()))

    def carried_columns(self, table: str) -> frozenset[str]:
        """
        Return the columns the file itself carried for ``table``.

        A backup older than a column gets it on open, holding its default:
        a restore must leave the setting it stands for alone.
        """
        conn = self.connection()
        # PRAGMA takes no bind parameters; the table names come from the
        # schema file, not from user input.
        columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
        return frozenset(columns - self._added_columns.get(table, frozenset()))

    def fetchall(
        self,
        table: str,
        columns: Iterable[str] = ("*",),
    ) -> list[sqlite3.Row]:
        """Return every row of ``table``. Used by the restore path."""
        cols = ", ".join(columns)
        conn = self.connection()
        # Table/column names come from sidecar schema, not user input.
        return conn.execute(f"SELECT {cols} FROM {table}").fetchall()  # noqa: S608

    def is_empty(self) -> bool:
        """Return True when every tracked table is empty — gates backfill."""
        conn = self.connection()
        # Skip schema_version — it's stamped on schema creation.
        rows = conn.execute(_IS_EMPTY_TABLES_SQL).fetchall()
        return all(
            conn.execute(
                f"SELECT 1 FROM {row['name']} LIMIT 1"  # noqa: S608
            ).fetchone()
            is None
            for row in rows
        )


_store_lock: Final[threading.Lock] = threading.Lock()
_store: SidecarStore | None = None


def get_store() -> SidecarStore:
    """
    Return the process-wide sidecar store.

    Uses ``CONFIG_PATH / "user_data.sqlite"`` from Django settings. Importing
    settings happens lazily so this module is safe to import before
    ``django.setup()``.
    """
    global _store  # noqa: PLW0603
    if _store is not None:
        return _store
    with _store_lock:
        # Double-checked: another thread may have populated between the
        # first read and the lock acquisition. Pyright can't see this and
        # would call the inner return unreachable.
        if _store is not None:
            return _store  # pyright: ignore[reportUnreachable]
        from codex.settings import CONFIG_PATH

        _store = SidecarStore(CONFIG_PATH / "user_data.sqlite")
        logger.debug(f"Sidecar store bound to {_store.path}")
        return _store


def reset_store_for_tests(path: Path | None = None) -> SidecarStore | None:
    """Reset the singleton, optionally rebinding to a test path."""
    global _store  # noqa: PLW0603
    with _store_lock:
        if _store is not None:
            _store.close()
        _store = SidecarStore(path) if path is not None else None
        return _store
