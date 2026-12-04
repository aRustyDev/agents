"""Unwired logical digests for four SQLite stores; not an anti-rollback fence.

The caller MUST hold one independently qualified exclusive boundary across
snapshot, reservation, operation and recovery. All writers must participate,
and the filesystem, parent directories and SQLite connections must be trusted
against replacement. The read transactions below do not create a common
point-in-time snapshot across databases or prevent another writer acting.

This reader does not cover policy and key configuration, authorization inputs,
or any other state outside these four stores. Those
must also be bound before a complete controller can use a checkpoint.
"""
from contextlib import ExitStack, closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat

import app_host
import owner_attestation
import writer_sequencer
import durable_preflight


class SnapshotError(Exception):
    """A store cannot be safely read in its expected logical form."""


_QUEUE_TABLE = ('CREATE TABLE deliveries (delivery TEXT PRIMARY KEY, digest TEXT UNIQUE NOT NULL, '
                'body BLOB NOT NULL, signature TEXT NOT NULL, event TEXT NOT NULL, status TEXT NOT NULL, target TEXT)')
_QUEUE_INDEX = 'CREATE INDEX deliveries_target_status ON deliveries(target, status)'
_QUEUE_STATES = ('queued', 'processing', 'needs_reconciliation', 'awaiting_reconciliation', 'completed', 'reconciled')


def _open_store(path):
    path = Path(os.path.abspath(os.fspath(path)))
    info = os.stat(path, follow_symlinks=False)
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
            or info.st_mode & 0o077 or info.st_nlink != 1):
        raise SnapshotError('Unsafe store file')
    # URI mode=ro prevents missing paths being silently recreated. A trusted
    # filesystem and external exclusion remain necessary to prevent TOCTOU.
    db = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=10)
    try:
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        if db.execute('PRAGMA quick_check').fetchall() != [('ok',)]:
            raise SnapshotError('Store integrity check failed')
    except BaseException:
        db.close()
        raise
    return db


def _digest(label, rows):
    # Version 3 includes queue and sequencer enrollment metadata; old
    # checkpoints cannot silently become valid under the new schema.
    digest = hashlib.sha256(b'issue-868/logical-store/v3\0' + label + b'\0')
    for row in rows:
        data = json.dumps(row, ensure_ascii=True, separators=(',', ':'), allow_nan=False).encode('ascii')
        digest.update(len(data).to_bytes(8, 'big'))
        digest.update(data)
    return digest.digest()


def _queue_digest(db):
    objects = db.execute("SELECT type, name, sql FROM sqlite_master WHERE sql IS NOT NULL").fetchall()
    if set(objects) != {('table', 'deliveries', _QUEUE_TABLE), ('index', 'deliveries_target_status', _QUEUE_INDEX),
                        ('table', 'queue_adoption', app_host._ADOPTION_SCHEMA)}:
        raise SnapshotError('Queue schema is incompatible')
    app_host.Store._require_adoption(db)
    app_host.Store._validate_delivery_records(db)

    def rows():
        yield ('queue-adoption', *db.execute('SELECT singleton, version, origin FROM queue_adoption').fetchone())
        # rowid affects claim ordering and must be covered. Body and signature
        # are hashed so neither raw webhook data nor signatures leave this API.
        for rowid, delivery, digest, body, signature, event, status, target in db.execute(
                'SELECT rowid, delivery, digest, body, signature, event, status, target '
                'FROM deliveries ORDER BY rowid'):
            if (type(rowid) is not int or rowid < 1 or type(delivery) is not str or not delivery
                    or type(digest) is not str or len(digest) != 64
                    or any(c not in '0123456789abcdef' for c in digest)
                    or type(body) is not bytes or hashlib.sha256(body).hexdigest() != digest
                    or type(signature) is not str or not signature or type(event) is not str or not event
                    or type(status) is not str or status not in _QUEUE_STATES
                    or (target is not None and type(target) is not str)):
                raise SnapshotError('Invalid queue state')
            if target is not None:
                try:
                    parsed = json.loads(target)
                except (ValueError, TypeError) as exc:
                    raise SnapshotError('Invalid queue target') from exc
                if (type(parsed) is not list or len(parsed) != 2
                        or any(type(x) is not int or x < 1 for x in parsed)
                        or json.dumps(parsed, separators=(',', ':')) != target):
                    raise SnapshotError('Invalid queue target')
            yield (rowid, delivery, digest, hashlib.sha256(signature.encode('utf-8')).hexdigest(), event, status, target)
    return _digest(b'queue', rows())


def _other_digest(sequencer, challenges, preflight, evidence):
    writer_sequencer.WriterSequencer._validate(sequencer)
    owner_attestation.ChallengeStore._validate(challenges)
    evidence._validate(preflight)
    entries = preflight.execute('SELECT repository_id, run_id, attempt, payload '
                                'FROM preflight_records ORDER BY repository_id, run_id, attempt').fetchall()
    if len(entries) > evidence.capacity:
        raise SnapshotError('Preflight ledger exceeds capacity')
    for repo, run, attempt, payload in entries:
        record = durable_preflight._decode(payload, evidence.config)
        if (repo, run, attempt) != (record.repository_id, record.run_id, record.attempt):
            raise SnapshotError('Preflight record identity mismatch')
    def rows():
        yield ('sequencer-enrollment', *sequencer.execute(
            'SELECT singleton, version, origin FROM sequencer_enrollment').fetchone())
        yield ('operations',)
        for row in sequencer.execute('SELECT id, kind, state FROM operations ORDER BY id'):
            yield row
        yield ('challenges',)
        for row in challenges.execute('SELECT nonce, created, used FROM challenges ORDER BY nonce'):
            yield row
        yield ('clock',)
        yield challenges.execute('SELECT id, latest FROM clock_watermark').fetchone()
        yield ('preflight-meta',)
        yield preflight.execute('SELECT id, config_digest, watermark FROM preflight_meta').fetchone()
        yield ('preflight-records',)
        yield from entries
    return _digest(b'sequencer-challenges-preflight', rows())


def snapshot(queue_path, sequencer_path, challenge_path, evidence):
    """Return two opaque digests suitable for the experimental checkpoint.

    Requires enrolled durable preflight evidence, a private, stable filesystem
    and an external lock covering every
    participating writer. No credentials, signed statements, raw webhook
    payloads or signatures are returned. This does not verify snapshot
    provenance, trust configuration, local recovery, or authority freshness.
    """
    try:
        if not isinstance(evidence, durable_preflight.DurablePreflightEvidence) or evidence._unavailable:
            raise SnapshotError('Enrolled preflight evidence is unavailable')
        paths = [os.path.abspath(os.fspath(path)) for path in (queue_path, sequencer_path, challenge_path, evidence.path)]
        if len(set(paths)) != 4:
            raise SnapshotError('Store paths must be distinct')
        with ExitStack() as stack:
            queue, sequencer, challenges, preflight = [stack.enter_context(closing(_open_store(path))) for path in paths]
            info = os.stat(evidence.path, follow_symlinks=False)
            if (info.st_dev, info.st_ino) != evidence._identity:
                raise SnapshotError('Enrolled preflight ledger was replaced')
            return _queue_digest(queue), _other_digest(sequencer, challenges, preflight, evidence)
    except (OSError, sqlite3.Error, UnicodeError, ValueError, app_host.HostError, owner_attestation.AttestationError,
            writer_sequencer.SequencerError, durable_preflight.DurablePreflightError) as exc:
        raise SnapshotError('Snapshot unavailable or invalid') from exc
