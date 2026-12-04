import contextlib
import os
import dataclasses
import hashlib
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from itertools import combinations

ASSETS = Path(__file__).resolve().parents[1] / 'assets/release-protection'
sys.path.insert(0, str(ASSETS))
import app_host
import test_graph_evidence
import durable_preflight
import experimental_checkpoint as checkpoint
TARGET = checkpoint.Target('callback', 101, 'release', 'approve', 42, 1, 100, 6)
import experimental_checkpoint_lock as checkpoint_lock
import experimental_snapshots as snapshots
import owner_attestation
import writer_sequencer


class SimulatedAuthority:
    """A test fake, not a durable or independent authority."""
    def __init__(self, record):
        self.record = record

    def read(self):
        return self.record

    def compare_and_swap(self, expected, replacement):
        if self.record != expected:
            return False
        self.record = replacement
        return True


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.paths = [str(Path(self.tmp.name) / name) for name in ('queue', 'sequencer', 'challenge', 'preflight')]
        self.queue = app_host.Store.initialize_fresh_offline(self.paths[0], operator_attests_new_and_reviewed=True)
        self.sequencer = writer_sequencer.WriterSequencer.initialize_fresh_offline(
            self.paths[1], operator_attests_new_and_reviewed=True)
        self.challenges = owner_attestation.ChallengeStore(self.paths[2], clock=lambda: 1000)
        self.fixture = test_graph_evidence.GraphEvidenceTests()
        self.fixture.setUp()
        graph = durable_preflight.preflight_evidence.graph_evidence
        self.fixture.cfg = graph.GraphConfig(**dataclasses.asdict(self.fixture.cfg))
        self.fixture.listing = graph.JobListing(**dataclasses.asdict(self.fixture.listing))
        self.fixture.list_jobs = self.fixture.list_jobs
        self.fixture.read_workflow = self.fixture.read
        self.now = 100
        self.preflight = durable_preflight.DurablePreflightEvidence(
            self.fixture.cfg, self.fixture.validate, lambda: contextlib.nullcontext(self.fixture), self.paths[3],
            clock=lambda: self.now, bootstrap=True)

    def read(self):
        return snapshots.snapshot(*self.paths[:3], self.preflight)

    def controller(self, authority, domain):
        control = checkpoint.Checkpoint(authority, self.read, domain, repository_id=101)
        return checkpoint_lock.SerializedCheckpoint(control, os.path.realpath(os.path.join(self.tmp.name, 'boundary.lock')))

    def test_snapshots_are_stable_and_do_not_expose_webhook_or_nonce(self):
        nonce = self.challenges.issue()
        self.assertTrue(self.queue.enqueue('delivery', b'sensitive-webhook-body', 'sensitive-signature',
                                           'deployment_protection_rule', 4, 5))
        first = self.read()
        self.assertEqual(first, self.read())
        self.assertEqual(tuple(map(len, first)), (32, 32))
        self.assertNotIn(b'sensitive-webhook-body', b''.join(first))
        self.assertNotIn(b'sensitive-signature', b''.join(first))
        self.assertNotIn(nonce.encode(), b''.join(first))

    def test_each_store_and_watermark_changes_digest(self):
        first = self.read()
        self.queue.enqueue('delivery', b'body', 'sha256=abc', 'event', 4, 5)
        queued = self.read()
        self.assertNotEqual(first[0], queued[0])
        self.assertEqual(first[1], queued[1])
        self.queue.claim()
        self.assertNotEqual(queued[0], self.read()[0])
        before = self.read()
        self.sequencer.run('mutation', lambda: None)
        self.assertNotEqual(before[1], self.read()[1])
        before = self.read()
        nonce = self.challenges.issue()
        self.assertNotEqual(before[1], self.read()[1])
        before = self.read()
        self.assertTrue(self.challenges.consume(nonce, 1000, 1100))
        self.assertNotEqual(before[1], self.read()[1])
        before = self.read()
        self.challenges.observe(1001)
        self.assertNotEqual(before[1], self.read()[1])
        before = self.read()
        self.assertTrue(self.preflight.submit('authenticated-token'))
        self.assertNotEqual(before[1], self.read()[1])
        before = self.read()
        self.assertTrue(self.preflight.matches(self.fixture.snapshot))
        self.assertNotEqual(before[1], self.read()[1])
        before = self.read()
        self.now = 101
        self.assertFalse(self.preflight.submit('bad-token'))
        self.assertNotEqual(before[1], self.read()[1])

    def test_four_store_format_cannot_match_v1_digest(self):
        # Old snapshots use a different domain even for an empty queue.
        old_empty = hashlib.sha256(b'issue-868/logical-store/v1\0queue\0').digest()
        self.assertNotEqual(old_empty, self.read()[0])

    def test_enrollment_markers_are_included_in_snapshot_digests(self):
        before = self.read()
        with closing(sqlite3.connect(self.paths[0])) as db, db:
            db.execute("UPDATE queue_adoption SET origin='reviewed_legacy'")
        queue_changed = self.read()
        self.assertNotEqual(before[0], queue_changed[0])
        self.assertEqual(before[1], queue_changed[1])
        with closing(sqlite3.connect(self.paths[1])) as db, db:
            db.execute("UPDATE sequencer_enrollment SET origin='reviewed_legacy'")
        self.assertNotEqual(queue_changed[1], self.read()[1])

    def test_preflight_schema_and_config_are_checked(self):
        with sqlite3.connect(self.paths[3]) as db:
            db.execute("UPDATE preflight_meta SET config_digest=?", ('0' * 64,))
        with self.assertRaises(snapshots.SnapshotError):
            self.read()
        with self.assertRaises(snapshots.SnapshotError):
            snapshots.snapshot(*self.paths[:3], None)

    def test_queue_order_is_covered(self):
        self.queue.enqueue('first', b'one', 's1', 'event', 4, 5)
        self.queue.enqueue('second', b'two', 's2', 'event', 4, 6)
        first = self.read()[0]
        with sqlite3.connect(self.paths[0]) as db:
            db.execute("UPDATE deliveries SET rowid=10 WHERE delivery='first'")
        self.assertNotEqual(first, self.read()[0])

    def test_old_store_snapshot_changes_checkpoint_digest(self):
        original = self.read()
        backups = [str(Path(self.tmp.name) / ('backup' + str(i))) for i in range(4)]
        for path, backup in zip(self.paths, backups):
            with sqlite3.connect(path) as source, sqlite3.connect(backup) as copy:
                source.backup(copy)
        self.queue.enqueue('delivery', b'body', 'sig', 'event', 4, 5)
        self.sequencer.run('callback', lambda: None)
        self.challenges.issue()
        self.assertTrue(self.preflight.submit('authenticated-token'))
        self.assertTrue(self.preflight.matches(self.fixture.snapshot))
        newer = self.read()
        self.assertNotEqual(checkpoint.snapshot_digest(original), checkpoint.snapshot_digest(newer))
        for index in range(4):
            # Restore one older store, leaving the others at their newer state.
            with sqlite3.connect(self.paths[index]) as source, sqlite3.connect(backups[index] + '.new') as copy:
                source.backup(copy)
            with sqlite3.connect(backups[index]) as source, sqlite3.connect(self.paths[index]) as copy:
                source.backup(copy)
            self.assertNotEqual(checkpoint.snapshot_digest(newer), checkpoint.snapshot_digest(self.read()))
            with sqlite3.connect(backups[index] + '.new') as source, sqlite3.connect(self.paths[index]) as copy:
                source.backup(copy)
        self.assertEqual(newer, self.read())

    def test_rejects_unexpected_schema_and_corrupt_queue_digest(self):
        self.queue.enqueue('delivery', b'body', 'sig', 'event', 4, 5)
        with sqlite3.connect(self.paths[0]) as db:
            db.execute("UPDATE deliveries SET digest=?", ('0' * 64,))
        with self.assertRaises(snapshots.SnapshotError):
            self.read()
        with sqlite3.connect(self.paths[0]) as db:
            db.execute('CREATE TABLE unexpected (id INTEGER)')
        with self.assertRaises(snapshots.SnapshotError):
            self.read()

    def test_readonly_rejects_missing_aliased_and_unsafe_paths(self):
        absent = str(Path(self.tmp.name) / 'missing')
        with self.assertRaises(snapshots.SnapshotError):
            snapshots.snapshot(absent, *self.paths[1:3], self.preflight)
        self.assertFalse(Path(absent).exists())
        with self.assertRaises(snapshots.SnapshotError):
            snapshots.snapshot(self.paths[0], self.paths[0], self.paths[2], self.preflight)
        os.chmod(self.paths[0], 0o644)
        with self.assertRaises(snapshots.SnapshotError):
            self.read()

    def test_wal_uncheckpointed_changes_are_included(self):
        before = self.read()
        with sqlite3.connect(self.paths[2]) as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.execute("INSERT INTO challenges VALUES (?, 1000, 0)", ('a' * 64,))
            db.commit()
            self.assertNotEqual(before[1], self.read()[1])

    def test_simulated_checkpoint_blocks_every_restored_store_combination(self):
        # Simulated authority and verifier: this exercises state binding, not
        # external authority durability or real recovery verification.
        old = [str(Path(self.tmp.name) / ('old' + str(i))) for i in range(4)]
        new = [str(Path(self.tmp.name) / ('new' + str(i))) for i in range(4)]
        for source_path, target_path in zip(self.paths, old):
            with sqlite3.connect(source_path) as source, sqlite3.connect(target_path) as target:
                source.backup(target)
        domain = 'a' * 64
        authority = SimulatedAuthority(checkpoint.Record(domain, 1, 'settled', checkpoint.snapshot_digest(self.read())))
        control = self.controller(authority, domain)
        def action():
            self.queue.enqueue('delivery', b'body', 'sig', 'event', 4, 5)
            self.sequencer.run('callback', lambda: None)
            self.challenges.issue()
            self.assertTrue(self.preflight.submit('authenticated-token'))
            self.assertTrue(self.preflight.matches(self.fixture.snapshot))
        control.run(TARGET, action)
        intent = authority.read()
        expected_digest = checkpoint.snapshot_digest(self.read())
        class SimulatedVerifier:
            def verify(self, record, digest, evidence):
                if (record, digest, evidence) != (intent, expected_digest, 'simulated'):
                    raise checkpoint.CheckpointError('unaccepted simulation evidence')
        control.recover(intent, 'simulated', SimulatedVerifier())
        for source_path, target_path in zip(self.paths, new):
            with sqlite3.connect(source_path) as source, sqlite3.connect(target_path) as target:
                source.backup(target)
        sink = []
        for count in range(1, 5):
            for indexes in combinations(range(4), count):
                with self.subTest(restored=indexes):
                    for index in indexes:
                        with sqlite3.connect(old[index]) as source, sqlite3.connect(self.paths[index]) as target:
                            source.backup(target)
                    with self.assertRaises(checkpoint.CheckpointError):
                        self.controller(authority, domain).run(TARGET, lambda: sink.append('called'))
                    self.assertEqual(sink, [])
                    for index in indexes:
                        with sqlite3.connect(new[index]) as source, sqlite3.connect(self.paths[index]) as target:
                            source.backup(target)

    def test_simulated_checkpoint_partial_action_keeps_intent_blocked(self):
        domain = 'b' * 64
        authority = SimulatedAuthority(checkpoint.Record(domain, 1, 'settled', checkpoint.snapshot_digest(self.read())))
        control = self.controller(authority, domain)
        def partial_action():
            self.queue.enqueue('delivery', b'body', 'sig', 'event', 4, 5)
            raise OSError('simulated uncertain side effect')
        with self.assertRaises(OSError):
            control.run(TARGET, partial_action)
        self.assertEqual(authority.read().phase, 'intent')
        sink = []
        with self.assertRaises(checkpoint.CheckpointError):
            self.controller(authority, domain).run(TARGET, lambda: sink.append('called'))
        self.assertEqual(sink, [])


if __name__ == '__main__':
    unittest.main()
