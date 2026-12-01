"""Serialize cooperating writers on one host; not an authorization fence.

Only synchronous operations explicitly routed through this component are
ordered. It cannot prevent direct GitHub writes or platform-initiated changes.
"""
from contextlib import closing, contextmanager
import fcntl
import os
import sqlite3
import stat
import uuid
from urllib.parse import quote


_TABLE = ("CREATE TABLE operations (id TEXT NOT NULL PRIMARY KEY "
          "CHECK(length(id)=32 AND id NOT GLOB '*[^0-9a-f]*'), "
          "kind TEXT NOT NULL CHECK(kind IN ('callback', 'mutation')), "
          "state TEXT NOT NULL CHECK(state IN ('active', 'uncertain', 'awaiting_reconciliation', "
          "'reconciled_applied', 'reconciled_not_applied')))")
_INDEX = ("CREATE UNIQUE INDEX one_unsettled_operation ON operations ((1)) "
          "WHERE state IN ('active', 'uncertain', 'awaiting_reconciliation')")
_ENROLLMENT = ("CREATE TABLE sequencer_enrollment (singleton INTEGER NOT NULL PRIMARY KEY "
               "CHECK(singleton=1), version INTEGER NOT NULL CHECK(version=1), "
               "origin TEXT NOT NULL CHECK(origin IN ('fresh', 'reviewed_legacy')))")


class SequencerError(Exception):
    """The sequencer cannot safely start or reconcile an operation."""


class WriterSequencer:
    """Keep one local operation active until completion or reconciliation.

    The database and lock must remain on a private persistent local filesystem
    controlled by one trusted host. An action must not return until its remote
    outcome is known. This component does not verify who can write to GitHub.
    """
    def __init__(self, path):
        self.path = os.path.abspath(os.fspath(path))
        self._validate_parent(self.path)
        self.lock_path = self.path + '.lock'
        self._database_identity = self._validate_file(self.path)
        self._lock_identity = self._validate_file(self.lock_path)
        with self._exclusive(), closing(self._connect()) as db:
            self._validate(db)

    @staticmethod
    def _validate_parent(path):
        parent = os.path.dirname(path)
        try:
            info = os.stat(parent, follow_symlinks=False)
            if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
                raise SequencerError('Sequencer directory is not private to its owner')
        except OSError as exc:
            raise SequencerError('Sequencer directory unavailable') from exc

    @staticmethod
    def _validate_file(path):
        try:
            if not hasattr(os, 'O_NOFOLLOW'):
                raise SequencerError('No-follow file access is unavailable')
            fd = os.open(path, os.O_RDWR | os.O_NOFOLLOW)
            with os.fdopen(fd, 'rb') as file:
                info = os.fstat(file.fileno())
                if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                        or info.st_mode & 0o077 or info.st_nlink != 1):
                    raise SequencerError('Sequencer files must be private regular files')
                return info.st_dev, info.st_ino
        except OSError as exc:
            raise SequencerError('Sequencer file unavailable') from exc

    def _connect(self):
        if self._validate_file(self.path) != self._database_identity:
            raise SequencerError('Sequencer database identity changed')
        return sqlite3.connect('file:' + quote(self.path, safe='/') + '?mode=rw', uri=True, timeout=30)

    @classmethod
    def initialize_fresh_offline(cls, path, *, operator_attests_new_and_reviewed):
        """Create only after a trusted operator asserts this is a new history."""
        if operator_attests_new_and_reviewed is not True:
            raise SequencerError('Explicit offline new-store review required')
        path = os.path.abspath(os.fspath(path))
        cls._validate_parent(path)
        if not hasattr(os, 'O_NOFOLLOW'):
            raise SequencerError('No-follow file access is unavailable')
        if any(os.path.lexists(path + suffix) for suffix in ('', '-wal', '-shm', '-journal', '.lock')):
            raise SequencerError('Sequencer path or recovery files already exist')
        try:
            for target in (path, path + '.lock'):
                fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_RDWR | os.O_NOFOLLOW, 0o600)
                os.close(fd)
            instance = cls.__new__(cls)
            instance.path, instance.lock_path = path, path + '.lock'
            instance._database_identity = cls._validate_file(path)
            instance._lock_identity = cls._validate_file(instance.lock_path)
            with instance._exclusive(), closing(instance._connect()) as db, db:
                db.execute('BEGIN IMMEDIATE')
                db.execute(_TABLE)
                db.execute(_INDEX)
                db.execute(_ENROLLMENT)
                db.execute("INSERT INTO sequencer_enrollment VALUES (1, 1, 'fresh')")
                instance._validate(db)
        except (OSError, sqlite3.DatabaseError):
            # Preserve partial files so a restart cannot silently re-enroll.
            raise SequencerError('Sequencer initialization unavailable; offline review required') from None
        return cls(path)

    @classmethod
    def adopt_legacy_offline(cls, path, *, operator_attests_stopped_and_drained):
        """Enroll exact-schema legacy history without changing operation rows."""
        if operator_attests_stopped_and_drained is not True:
            raise SequencerError('Explicit offline legacy review and drain required')
        path = os.path.abspath(os.fspath(path))
        cls._validate_parent(path)
        cls._validate_file(path)
        cls._validate_file(path + '.lock')
        if any(os.path.lexists(path + suffix) for suffix in ('-wal', '-shm', '-journal')):
            raise SequencerError('Sequencer recovery files require offline review')
        instance = cls.__new__(cls)
        instance.path, instance.lock_path = path, path + '.lock'
        instance._database_identity = cls._validate_file(path)
        instance._lock_identity = cls._validate_file(instance.lock_path)
        with instance._exclusive(), closing(instance._connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            instance._validate(db, legacy=True)
            db.execute(_ENROLLMENT)
            db.execute("INSERT INTO sequencer_enrollment VALUES (1, 1, 'reviewed_legacy')")
            instance._validate(db)
        return cls(path)

    @staticmethod
    def _validate(db, *, legacy=False):
        objects = db.execute("SELECT type, name, sql FROM sqlite_master WHERE sql IS NOT NULL").fetchall()
        expected = {('table', 'operations', _TABLE), ('index', 'one_unsettled_operation', _INDEX)}
        if not legacy:
            expected.add(('table', 'sequencer_enrollment', _ENROLLMENT))
        if set(objects) != expected:
            raise SequencerError('Sequencer schema is incompatible')
        if not legacy:
            rows = db.execute('SELECT singleton, version, origin FROM sequencer_enrollment').fetchall()
            if rows not in ([(1, 1, 'fresh')], [(1, 1, 'reviewed_legacy')]):
                raise SequencerError('Sequencer enrollment is unavailable')
        invalid = db.execute("SELECT 1 FROM operations WHERE id IS NULL OR typeof(id) <> 'text' "
                             "OR length(id) <> 32 OR id GLOB '*[^0-9a-f]*' "
                             "OR kind IS NULL OR kind NOT IN ('callback', 'mutation') "
                             "OR state IS NULL OR state NOT IN ('active', 'uncertain', 'awaiting_reconciliation', "
                             "'reconciled_applied', 'reconciled_not_applied') LIMIT 1").fetchone()
        duplicates = db.execute("SELECT 1 FROM operations GROUP BY id HAVING count(*) > 1 LIMIT 1").fetchone()
        if invalid or duplicates:
            raise SequencerError('Sequencer state is invalid')

    @contextmanager
    def _exclusive(self):
        try:
            fd = os.open(self.lock_path, os.O_RDWR | getattr(os, 'O_NOFOLLOW', 0))
        except OSError as exc:
            raise SequencerError('Sequencer lock unavailable') from exc
        try:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                    or info.st_mode & 0o077 or info.st_nlink != 1
                    or (info.st_dev, info.st_ino) != self._lock_identity):
                raise SequencerError('Sequencer lock is not private')
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise SequencerError('Another cooperating operation is active') from exc
            try:
                yield
            finally:
                fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)

    def _reserve(self, kind):
        operation_id = uuid.uuid4().hex
        try:
            with closing(self._connect()) as db, db:
                db.execute('BEGIN IMMEDIATE')
                self._validate(db)
                db.execute("INSERT INTO operations (id, kind, state) VALUES (?, ?, 'active')",
                           (operation_id, kind))
        except sqlite3.IntegrityError as exc:
            raise SequencerError('An earlier operation requires reconciliation') from exc
        return operation_id

    def _finish(self, operation_id, state):
        with closing(self._connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            self._validate(db)
            changed = db.execute("UPDATE operations SET state=? WHERE id=? AND state='active'",
                                 (state, operation_id)).rowcount
            if changed != 1:
                raise SequencerError('Active operation is unavailable')

    def run(self, kind, action):
        """Run one cooperating synchronous callback or mutation.

        An action exception leaves the operation uncertain. A process crash or
        lock-cleanup error leaves it active. A successful action remains blocked
        awaiting explicit reconciliation. No state expires or retries itself.
        """
        if kind not in ('callback', 'mutation') or not callable(action):
            raise SequencerError('Invalid cooperating operation')
        with self._exclusive():
            operation_id = self._reserve(kind)
            try:
                result = action()
            except BaseException:
                self._finish(operation_id, 'uncertain')
                raise
        # Both pre- and post-commit states block other operations, including
        # if the local database reports an ambiguous finalization failure.
        self._finish(operation_id, 'awaiting_reconciliation')
        return result

    def unresolved(self):
        """Return nonsecret operation identity for operator investigation."""
        with closing(self._connect()) as db:
            db.execute('BEGIN')
            self._validate(db)
            return db.execute("SELECT id, kind, state FROM operations "
                              "WHERE state IN ('active', 'uncertain', 'awaiting_reconciliation')").fetchone()

    def reconcile(self, operation_id, outcome):
        """Record an independently established outcome; never perform a retry."""
        if (not isinstance(operation_id, str) or len(operation_id) != 32
                or any(c not in '0123456789abcdef' for c in operation_id)
                or outcome not in ('applied', 'not_applied')):
            raise SequencerError('Invalid reconciliation')
        with self._exclusive(), closing(self._connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            self._validate(db)
            changed = db.execute("UPDATE operations SET state=? WHERE id=? "
                                 "AND state IN ('active', 'uncertain', 'awaiting_reconciliation')",
                                 ('reconciled_' + outcome, operation_id)).rowcount
            if changed != 1:
                raise SequencerError('Unsettled operation not found')
