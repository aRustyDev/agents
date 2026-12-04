"""Experimental persistent preflight evidence; not an admission fence.

The database serializes cooperating local readers and preserves pinned job IDs,
expiry tombstones and a clock high-water mark across restarts. Restoring an old
valid database can undo all of them. Independent anti-rollback protection, a
trusted clock and independently qualified GitHub fences remain mandatory. This
module is not wired into host_runner.

A storage error poisons only this process's instance. If a clock or expiry
observation fails to commit, another process or restart can see an older valid
watermark. A shared, independently durable quarantine is required before this
component can safely participate in the controller.
"""
from contextlib import closing
from dataclasses import asdict, replace
import hashlib
import json
import math
import os
import re
import sqlite3
import stat
import threading

import preflight_evidence


_TABLE = ('CREATE TABLE preflight_records (repository_id INTEGER NOT NULL, run_id INTEGER NOT NULL, '
          'attempt INTEGER NOT NULL, payload TEXT NOT NULL, PRIMARY KEY (repository_id, run_id, attempt))')
_META = ('CREATE TABLE preflight_meta (id INTEGER NOT NULL PRIMARY KEY CHECK(id=1), '
         'config_digest TEXT NOT NULL, watermark REAL NOT NULL)')
_MAX_INTEGER = 9223372036854775807


class DurablePreflightError(Exception):
    """Persistent preflight storage cannot be trusted."""


def _config_digest(config, capacity):
    raw = json.dumps({'config': asdict(config), 'capacity': capacity}, sort_keys=True,
                     separators=(',', ':'), ensure_ascii=True).encode('ascii')
    return hashlib.sha256(b'issue-868/preflight-config/v1\0' + raw).hexdigest()


def _clock(value):
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 < value <= _MAX_INTEGER:
        raise DurablePreflightError('Invalid trusted clock')
    return value


def _decode(payload, config):
    def pairs(values):
        out = {}
        for key, value in values:
            if key in out:
                raise ValueError('duplicate field')
            out[key] = value
        return out
    try:
        obj = json.loads(payload, object_pairs_hook=pairs)
        if not isinstance(obj, dict) or set(obj) != set(preflight_evidence._Record.__dataclass_fields__):
            raise ValueError('unexpected fields')
        record = preflight_evidence._Record(**obj)
        numeric = (record.repository_id, record.workflow_id, record.run_id, record.attempt,
                   record.check_run_id, record.preflight_job_id, record.expires)
        if (any(type(v) is not int or not 0 < v <= _MAX_INTEGER for v in numeric)
                or record.attempt != 1 or type(record.expired) is not bool
                or (record.protected_job_id is not None and
                    (type(record.protected_job_id) is not int or not 0 < record.protected_job_id <= _MAX_INTEGER))
                or (record.protected_check_run_id is not None and
                    (type(record.protected_check_run_id) is not int or not 0 < record.protected_check_run_id <= _MAX_INTEGER))
                or ((record.protected_job_id is None) != (record.protected_check_run_id is None))
                or not isinstance(record.sha, str) or not re.fullmatch(r'[0-9a-f]{40}', record.sha)
                or record.repository_id != config.repository_id or record.workflow_id != config.run_workflow_id
                or record.workflow_path != config.workflow_path or record.ref != config.default_ref
                or record.event != config.event):
            raise ValueError('invalid record')
        if _encode(record) != payload:
            raise ValueError('noncanonical record')
        return record
    except (ValueError, TypeError, KeyError) as exc:
        raise DurablePreflightError('Invalid preflight record') from exc


def _encode(record):
    return json.dumps(asdict(record), sort_keys=True, separators=(',', ':'), ensure_ascii=True)


class _DatabaseLock:
    """Hold a SQLite write transaction around each existing state transition."""
    def __init__(self, owner):
        self.owner = owner
        self.thread_lock = threading.Lock()
        self.db = None

    def __enter__(self):
        self.thread_lock.acquire()
        try:
            if self.owner._unavailable:
                raise DurablePreflightError('Preflight storage requires investigation')
            self.db = self.owner._connect()
            self.db.execute('BEGIN IMMEDIATE')
            self.owner._validate(self.db)
            rows = self.db.execute('SELECT repository_id, run_id, attempt, payload FROM preflight_records').fetchall()
            if len(rows) > self.owner.capacity:
                raise DurablePreflightError('Preflight ledger exceeds capacity')
            records = {}
            for repo, run, attempt, payload in rows:
                record = _decode(payload, self.owner.config)
                key = (repo, run, attempt)
                if key != (record.repository_id, record.run_id, record.attempt) or key in records:
                    raise DurablePreflightError('Preflight record identity mismatch')
                records[key] = record
            self.owner._records = records
            return self
        except BaseException:
            self.owner._unavailable = True
            try:
                if self.db is not None:
                    self.db.close()
            finally:
                self.db = None
                self.thread_lock.release()
            raise

    def __exit__(self, typ, value, traceback):
        try:
            if typ is not None:
                self.db.rollback()
                return False
            if len(self.owner._records) > self.owner.capacity:
                raise DurablePreflightError('Preflight ledger exceeds capacity')
            self.db.execute('DELETE FROM preflight_records')
            for key, record in self.owner._records.items():
                payload = _encode(record)
                validated = _decode(payload, self.owner.config)
                if key != (validated.repository_id, validated.run_id, validated.attempt):
                    raise DurablePreflightError('Preflight record identity mismatch')
                self.db.execute('INSERT INTO preflight_records VALUES (?, ?, ?, ?)', (*key, payload))
            self.db.commit()
            return False
        except BaseException:
            self.owner._unavailable = True
            raise
        finally:
            try:
                self.db.close()
            except BaseException:
                self.owner._unavailable = True
                raise
            finally:
                self.db = None
                self.thread_lock.release()


class DurablePreflightEvidence(preflight_evidence.PreflightEvidence):
    """Persist preflight state on one protected local filesystem.

    Bootstrap is explicit, exclusive, and only for independently reviewed new
    deployments. Never bootstrap a missing or restored existing store to regain
    availability. All mutation must still participate in a common qualified
    anti-rollback boundary, which is not supplied here.
    """
    def __init__(self, config, validator, reader_factory, path, *, clock, capacity=1024,
                 max_inflight=8, bootstrap=False):
        super().__init__(config, validator, reader_factory, clock=clock, capacity=capacity,
                         max_inflight=max_inflight)
        if type(bootstrap) is not bool:
            raise DurablePreflightError('Invalid bootstrap option')
        self.path = os.path.abspath(os.fspath(path))
        self.config_digest = _config_digest(config, capacity)
        self._unavailable = False
        try:
            parent = os.stat(os.path.dirname(self.path), follow_symlinks=False)
            if not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.geteuid() or parent.st_mode & 0o077:
                raise DurablePreflightError('Preflight directory is not private')
            flags = os.O_RDWR | getattr(os, 'O_NOFOLLOW', 0)
            if bootstrap:
                flags |= os.O_CREAT | os.O_EXCL
            fd = os.open(self.path, flags, 0o600)
            try:
                info = os.fstat(fd)
                if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                        or info.st_mode & 0o077 or info.st_nlink != 1):
                    raise DurablePreflightError('Preflight database is not private')
                self._identity = (info.st_dev, info.st_ino)
            finally:
                os.close(fd)
        except OSError as exc:
            raise DurablePreflightError('Preflight storage unavailable') from exc
        with closing(self._connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            if bootstrap:
                db.execute(_TABLE)
                db.execute(_META)
                db.execute('INSERT INTO preflight_meta VALUES (1, ?, ?)', (self.config_digest, _clock(clock())))
            self._validate(db)
        self._lock = _DatabaseLock(self)

    def _connect(self):
        # mode=rw refuses to recreate a missing database after initialization.
        from pathlib import Path
        info = os.stat(self.path, follow_symlinks=False)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_mode & 0o077 or info.st_nlink != 1
                or (info.st_dev, info.st_ino) != self._identity):
            raise DurablePreflightError('Preflight database was replaced')
        return sqlite3.connect(Path(self.path).as_uri() + '?mode=rw', uri=True, timeout=10)

    def _validate(self, db):
        objects = db.execute("SELECT type, name, sql FROM sqlite_master WHERE sql IS NOT NULL").fetchall()
        if set(objects) != {('table', 'preflight_records', _TABLE), ('table', 'preflight_meta', _META)}:
            raise DurablePreflightError('Preflight schema is incompatible')
        meta = db.execute('SELECT id, config_digest, watermark, typeof(id), typeof(config_digest), '
                          'typeof(watermark) FROM preflight_meta').fetchall()
        if (len(meta) != 1 or meta[0][0] != 1 or meta[0][1] != self.config_digest
                or meta[0][3:] not in (('integer', 'text', 'integer'), ('integer', 'text', 'real'))):
            raise DurablePreflightError('Preflight configuration mismatch')
        _clock(meta[0][2])

    def submit(self, token):
        # The base class deliberately suppresses errors in its final expiry
        # observation. A durable store failure there must override success.
        accepted = super().submit(token)
        return accepted and not self._unavailable

    def _expire_locked(self, now):
        now = _clock(now)
        db = self._lock.db
        previous = db.execute('SELECT watermark FROM preflight_meta WHERE id=1').fetchone()[0]
        if now < previous:
            raise DurablePreflightError('Trusted clock moved backward')
        db.execute('UPDATE preflight_meta SET watermark=? WHERE id=1', (now,))
        # Keep all expired records, even unpinned ones, as irreversible replay
        # tombstones. Capacity exhaustion denies new evidence until safe offline
        # recovery; no record is automatically removed.
        self._records = {key: replace(record, expired=True) if record.expires <= now else record
                         for key, record in self._records.items()}
