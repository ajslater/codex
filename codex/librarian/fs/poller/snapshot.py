"""Filesystem and database snapshot classes for change detection."""

import os
from collections.abc import Iterator
from pathlib import Path
from stat import S_ISDIR

from django.db.models import Model

from codex.librarian.fs.filters import is_ignored_basename, match_comic
from codex.librarian.fs.gone import GONE_ERRORS
from codex.models import Comic, FailedImport, Folder

IGNORE_ST_DEV = 0
#: Unreadable paths named in the one summary warning a walk emits.
_UNREADABLE_EXAMPLES = 3


class Snapshot:
    """Base snapshot: a mapping of paths to stat results."""

    def __init__(self, root: str, logger_, *, ignore_device: bool = True) -> None:
        """Initialize empty snapshot."""
        self._root = root
        self.log = logger_
        self._ignore_device = ignore_device
        self._stat_info: dict[str, os.stat_result] = {}
        self._device_inode_to_path: dict[tuple[int, int], str] = {}
        # Inodes seen on more than one path within this snapshot. With
        # ``_ignore_device=True`` (Docker/multi-mount) or after a remount
        # rotates the kernel's inode space, an inode key is no longer a
        # unique file identity, so it must NOT drive move detection — a
        # collided inode could otherwise pair an unrelated delete/add and
        # let the importer reparent comics under the wrong folder. ``path``
        # returns ``None`` for these, so such pairs fall through to the
        # diff's signature tier instead.
        self._ambiguous_inodes: set[tuple[int, int]] = set()
        # ``DatabaseSnapshot`` populates this with the source model for
        # each path so the poller can refresh stale stats by model.
        # ``DiskSnapshot`` leaves it empty.
        self._path_to_model: dict[str, type[Model]] = {}
        # Paths the walk could not read. Their absence from ``paths``
        # proves nothing, so the diff must not call them deleted.
        # ``DatabaseSnapshot`` never populates this.
        self._unreadable: set[str] = set()
        # Rows already stamped as missing. They stay in ``paths`` -- a
        # file that comes back must not read as ``added`` or it would
        # mint a new row and lose the read states -- but the diff must not
        # re-report them as deleted on every poll. ``DiskSnapshot``
        # never populates this.
        self._missing: set[str] = set()

    def _inode(self, st: os.stat_result) -> tuple[int, int]:
        """Build a device:inode Key."""
        st_dev = IGNORE_ST_DEV if self._ignore_device else st.st_dev
        return (st_dev, st.st_ino)

    def _set_lookups(self, path: str, st: os.stat_result) -> None:
        """Populate the lookup dicts for a single path."""
        self._stat_info[path] = st
        inode_key = self._inode(st)
        existing = self._device_inode_to_path.get(inode_key)
        if existing is not None and existing != path:
            # Collision: this inode now maps to two distinct paths. Flag it
            # so ``path`` refuses to use it for move matching.
            self._ambiguous_inodes.add(inode_key)
        self._device_inode_to_path[inode_key] = path

    @property
    def paths(self) -> frozenset[str]:
        """All known paths."""
        return frozenset(self._stat_info.keys())

    @property
    def unreadable(self) -> frozenset[str]:
        """
        Paths that could not be read, and the roots of subtrees that could not.

        A path here is missing from ``paths`` because the filesystem
        refused to answer, not because it is gone. ``SnapshotDiff``
        withholds these and everything under them from ``deleted``.
        """
        return frozenset(self._unreadable)

    @property
    def missing(self) -> frozenset[str]:
        """
        Paths whose rows are already stamped as missing.

        Still present in ``paths``, so a returning file is neither added
        nor deleted and keeps its row. ``SnapshotDiff`` subtracts these
        from ``deleted`` so a pending row is reported once, not on every
        poll for the whole retention window.
        """
        return frozenset(self._missing)

    def inode(self, path: str) -> tuple[int, int]:
        """Return (device, inode) for a path."""
        st = self._stat_info[path]
        return self._inode(st)

    def path(self, st_lookup: tuple[int, int]) -> str | None:
        """Return the path for a device, inode pair, or None if ambiguous."""
        if st_lookup in self._ambiguous_inodes:
            # An inode shared by multiple paths can't identify a unique
            # rename target; suppress the match so the diff falls back to
            # delete+add rather than risking a wrong-folder reparent.
            return None
        return self._device_inode_to_path.get(st_lookup)

    def is_ambiguous_inode(self, st_lookup: tuple[int, int]) -> bool:
        """Return whether this inode maps to more than one path here."""
        return st_lookup in self._ambiguous_inodes

    def mtime(self, path: str) -> float:
        """Return mtime for a path."""
        return self._stat_info[path].st_mtime

    def size(self, path: str) -> int:
        """Return size for a path."""
        return self._stat_info[path].st_size

    def is_dir(self, path: str) -> bool:
        """Return whether path is a directory."""
        return S_ISDIR(self._stat_info[path].st_mode)

    def is_cover(self, path: str) -> bool:  # noqa: ARG002
        """Covers no longer live inside libraries; always False."""
        return False

    def stat(self, path: str) -> os.stat_result:
        """Return the raw stat for a path."""
        return self._stat_info[path]

    def model_for_path(self, path: str) -> type[Model] | None:
        """
        Return the source model for a DB-snapshot path, or None.

        Only meaningful on ``DatabaseSnapshot``. Used by Phase-3 stale-
        stat refresh to bulk-update each affected row by its native
        model.
        """
        return self._path_to_model.get(path)


class DiskSnapshot(Snapshot):
    """Snapshot of the filesystem taken by walking a directory tree."""

    def __init__(
        self,
        root: str,
        logger_,
        *,
        recursive: bool = True,
        follow_symlinks: bool = True,
        ignore_device: bool = True,
    ) -> None:
        """Walk the directory and stat every entry."""
        super().__init__(root, logger_, ignore_device=ignore_device)
        self._recursive = recursive
        self._follow_symlinks = follow_symlinks
        self._init_walk()

    def _init_walk(self):
        """Walk disk fs tree."""
        root_stat = Path(self._root).stat()
        self._set_lookups(self._root, root_stat)
        self._walk(self._root)
        self._warn_unreadable()

    def _warn_unreadable(self) -> None:
        """
        Summarize what the walk could not read, once.

        Per-entry failures log at debug because a share that drops mid
        walk fails every entry under it, and an hourly poll would print
        thousands of warnings. One line per walk is what a user needs to
        connect "my comics vanished" to "the mount was unreadable".
        """
        if not self._unreadable:
            return
        examples = ", ".join(sorted(self._unreadable)[:_UNREADABLE_EXAMPLES])
        reason = (
            f"{len(self._unreadable)} paths under {self._root} could not be"
            f" read ({examples}...). Deletes under them are withheld until"
            " they can be read again."
        )
        self.log.warning(reason)

    def _should_include(self, path: Path, *, is_dir: bool) -> bool:
        """Decide whether a scanned entry belongs in the snapshot."""
        if is_dir:
            return self._recursive
        return match_comic(path)

    def _walk(self, root: str) -> None:
        """Walk the directory tree and populate lookups."""
        try:
            scandir = os.scandir(root)
        except GONE_ERRORS:
            # Deleted between its parent's scan and this one. Genuinely
            # gone, so the diff may delete its rows as usual.
            self.log.debug(f"Skipping vanished directory {root}")
            return
        except OSError as exc:
            # A single unreadable directory (permission denied, or a
            # share that dropped) must not abort the whole library poll
            # — otherwise one locked folder crashes the poller thread
            # and no other folder gets scanned (issue #795). Skip it and
            # keep walking the rest of the tree, matching the
            # ``os.walk`` default-onerror behavior the watcher relies
            # on. Recording it keeps the children it did not list out of
            # the delete set: unread is not the same as absent.
            self._unreadable.add(root)
            self.log.warning(f"Skipping unreadable directory {root}: {exc}")
            return
        with scandir:
            for entry in scandir:
                # Walking only the surviving children means the recursion
                # never enters an ignored dir (``.git`` / ``.Trashes`` /
                # ``@eaDir`` / ``#recycle`` / …), so a per-component check
                # at each scandir level suffices — no need to re-check
                # ancestors. See ``filters._IGNORED_BASENAMES`` /
                # ``_IGNORED_BASENAME_PREFIXES`` for the registered rules.
                if is_ignored_basename(entry.name):
                    continue
                try:
                    is_dir = entry.is_dir(follow_symlinks=self._follow_symlinks)
                    if not self._should_include(Path(entry.path), is_dir=is_dir):
                        continue
                    st = entry.stat(follow_symlinks=self._follow_symlinks)
                except GONE_ERRORS:
                    # A dangling symlink or an entry that vanished
                    # mid-scan. Really gone; let the diff delete it.
                    self.log.debug(f"Skipping vanished entry {entry.path}")
                    continue
                except OSError as exc:
                    # The entry is listed by its parent but will not
                    # stat. It keeps its own path, and everything below
                    # it, out of the snapshot — which is how one failed
                    # stat used to read as a whole publisher being
                    # deleted. Record it so the diff withholds them.
                    self._unreadable.add(entry.path)
                    self.log.debug(f"Skipping unreadable entry {entry.path}: {exc}")
                    continue
                self._set_lookups(entry.path, st)
                if is_dir:
                    self._walk(entry.path)


class DatabaseSnapshot(Snapshot):
    """Snapshot of what the Codex database knows about a library's files."""

    _MODELS = (Folder, Comic, FailedImport)
    _STAT_LEN = 10

    def __init__(
        self,
        root: str,
        logger_,
        *,
        ignore_device: bool = True,
    ) -> None:
        """Build snapshot from database records for the given library root."""
        super().__init__(root, logger_, ignore_device=ignore_device)
        self._init_walk()

    def _init_walk(self):
        """Walk database fs tree."""
        root_path = Path(self._root)
        if not root_path.is_dir():
            self.log.warning(f"{self._root} not found, cannot snapshot.")
            return

        # Add the library root itself
        root_stat = root_path.stat()
        self._set_lookups(self._root, root_stat)

        for model, wp in self._walk(self._root, self._MODELS):
            st = self._create_stat(wp)
            self._set_lookups(wp["path"], st)
            if wp["missing_since"] is not None:
                self._missing.add(wp["path"])
            # Track which model owns each path so the poller's stale-
            # stat refresh can bulk-update by model. Model order in
            # ``_MODELS`` puts ``Comic`` after ``Folder``, so on the
            # rare path collision the comic-owned mapping wins —
            # matches the legacy ``_set_lookups`` overwrite behavior.
            self._path_to_model[wp["path"]] = model

    @staticmethod
    def _walk(root: str, models: tuple) -> Iterator[tuple[type[Model], dict]]:
        """Yield (model, {path, stat, missing_since}) for every row."""
        for model in models:
            qs = (
                model.objects.filter(library__path=root)
                .order_by("path")
                .values("path", "stat", "missing_since")
            )
            for wp in qs:
                yield model, wp

    def _create_stat(self, wp: dict) -> os.stat_result:
        """
        Turn a database JSON stat array into an os.stat_result.

        The stat this returns is not only the modified-or-not test: it
        is the move detector's evidence base, and
        ``SnapshotDiff._signature`` pairs an inode-losing move on
        (name, size, mtime). A Force Update used to zero every mtime
        here to make everything read as modified, which also made every
        signature unmatchable — so force turned a move into a delete
        plus an add and stamped the comic's row, read states and all.
        Force is a property of the diff, not of what the database
        knows; ``SnapshotDiff(force=True)`` carries it now.
        """
        stat = wp["stat"]
        if not stat or len(stat) != self._STAT_LEN:
            path = Path(wp["path"])
            if path.exists():
                self.log.debug(f"Force modify path with missing db stat: {path}")
                stat = list(path.stat())
                stat[8] = 0.0  # Fake mtime triggers modified event
            else:
                self.log.debug(
                    f"Force delete missing path with missing db stat: {path}"
                )
                stat = list(Comic.ZERO_STAT)

        return os.stat_result(tuple(stat))
