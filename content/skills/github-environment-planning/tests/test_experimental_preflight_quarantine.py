import contextlib
import dataclasses
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest import mock

ASSETS = Path(__file__).resolve().parents[1] / 'assets/release-protection'
sys.path.insert(0, str(ASSETS))
import app_host
import durable_preflight
import experimental_checkpoint as checkpoint
import experimental_checkpoint_lock as locking
import experimental_preflight_quarantine as quarantine
import experimental_snapshots as snapshots
import owner_attestation
import preflight_evidence
import test_graph_evidence
import writer_sequencer

DOMAIN = 'a' * 64
REPOSITORY = 101
CALLBACK = checkpoint.Target('callback', REPOSITORY, 'release', 'approve', 42, 1, 10, 6)


class FakeAuthority:
    """In-memory CAS simulator; it is not a rollback-resistant authority."""
    def __init__(self, digest):
        self.record = checkpoint.Record(DOMAIN, 1, 'settled', digest)
        self.lock = threading.Lock()
        self.fail = None

    def read(self):
        with self.lock:
            if self.fail == 'read':
                raise OSError('unavailable')
            return self.record

    def compare_and_swap(self, expected, replacement):
        with self.lock:
            if self.fail == 'before':
                raise OSError('request did not arrive')
            if self.record != expected:
                return False
            self.record = replacement
            if self.fail == 'after':
                raise OSError('lost response after reservation')
            return True


class SharedQuarantineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = str(Path(self.tmp.name) / 'preflight.sqlite')
        self.queue_path = str(Path(self.tmp.name) / 'queue.sqlite')
        self.sequencer_path = str(Path(self.tmp.name) / 'sequencer.sqlite')
        self.challenges_path = str(Path(self.tmp.name) / 'challenges.sqlite')
        self.lock_path = os.path.realpath(str(Path(self.tmp.name) / 'shared.lock'))
        self.fixture = test_graph_evidence.GraphEvidenceTests()
        self.fixture.setUp()
        self.fixture.cfg = preflight_evidence.graph_evidence.GraphConfig(**dataclasses.asdict(self.fixture.cfg))
        self.fixture.listing = preflight_evidence.graph_evidence.JobListing(**dataclasses.asdict(self.fixture.listing))
        self.fixture.read_workflow = self.fixture.read
        self.now = 100
        self.evidence = self.open(bootstrap=True)
        app_host.Store.initialize_fresh_offline(self.queue_path, operator_attests_new_and_reviewed=True)
        writer_sequencer.WriterSequencer.initialize_fresh_offline(
            self.sequencer_path, operator_attests_new_and_reviewed=True)
        owner_attestation.ChallengeStore(self.challenges_path, clock=lambda: self.now)
        self.authority = FakeAuthority(checkpoint.snapshot_digest(self.snapshot()))

    def open(self, bootstrap=False):
        return durable_preflight.DurablePreflightEvidence(
            self.fixture.cfg, self.fixture.validate, lambda: contextlib.nullcontext(self.fixture), self.path,
            clock=lambda: self.now, capacity=2, bootstrap=bootstrap)

    def snapshot(self):
        return snapshots.snapshot(self.queue_path, self.sequencer_path, self.challenges_path, self.evidence)

    def control(self):
        core = checkpoint.Checkpoint(self.authority, self.snapshot, DOMAIN, repository_id=REPOSITORY)
        return locking.SerializedCheckpoint(core, self.lock_path)

    def wrapper(self, evidence=None):
        return quarantine.QuarantinedPreflight(evidence or self.evidence, self.control(), repository_id=REPOSITORY)

    def test_preflight_reserves_before_action_and_blocks_callback(self):
        self.assertTrue(self.wrapper().submit('authenticated-token'))
        intent = self.authority.read()
        self.assertEqual((intent.phase, intent.target.kind, intent.target.action), ('intent', 'preflight', 'submit'))
        with self.assertRaises(checkpoint.CheckpointError):
            self.control().run(CALLBACK, lambda: self.fail('callback must remain blocked'))

    def test_callback_intent_blocks_preflight(self):
        self.assertEqual(self.control().run(CALLBACK, lambda: 'done'), 'done')
        with mock.patch.object(self.evidence, 'submit', side_effect=AssertionError('must not observe')) as call:
            self.assertFalse(self.wrapper().submit('authenticated-token'))
            call.assert_not_called()

    def test_failed_expiry_commit_blocks_other_instance_after_clock_rewind(self):
        # Seed before simulated enrollment; production bootstrap needs review.
        self.assertTrue(self.evidence.submit('authenticated-token'))
        self.assertTrue(self.evidence.matches(self.fixture.snapshot))
        self.authority = FakeAuthority(checkpoint.snapshot_digest(self.snapshot()))
        connect = self.evidence._connect
        class FailingCommit:
            def __init__(self, db):
                self.db = db
            def __getattr__(self, name):
                return getattr(self.db, name)
            def commit(self):
                raise OSError('simulated commit failure')
        self.now = 110
        with mock.patch.object(self.evidence, '_connect', side_effect=lambda: FailingCommit(connect())):
            self.assertFalse(self.wrapper().matches(self.fixture.snapshot))
        self.assertEqual(self.authority.read().target.action, 'matches')
        self.now = 100
        restarted = self.open()
        with mock.patch.object(restarted, 'matches', side_effect=AssertionError('must not observe')) as call:
            self.assertFalse(self.wrapper(restarted).matches(self.fixture.snapshot))
            call.assert_not_called()

    def test_lost_or_rejected_reservation_never_observes_preflight(self):
        for mode in ('read', 'before', 'after'):
            with self.subTest(mode=mode):
                self.authority = FakeAuthority(checkpoint.snapshot_digest(self.snapshot()))
                self.authority.fail = mode
                with mock.patch.object(self.evidence, 'submit', side_effect=AssertionError('must not observe')) as call:
                    self.assertFalse(self.wrapper().submit('authenticated-token'))
                    call.assert_not_called()
                if mode == 'after':
                    self.authority.fail = None
                    self.assertFalse(self.wrapper(self.open()).submit('authenticated-token'))
                    self.assertEqual(self.authority.read().phase, 'intent')

    def test_running_preflight_and_callback_exclude_each_other(self):
        entered, release = threading.Event(), threading.Event()
        outcomes = []
        def hold(_token):
            entered.set()
            if not release.wait(5):
                raise RuntimeError('timed out')
            return True
        with mock.patch.object(self.evidence, 'submit', side_effect=hold):
            worker = threading.Thread(target=lambda: outcomes.append(self.wrapper().submit('token')))
            worker.start()
            try:
                self.assertTrue(entered.wait(5))
                with self.assertRaises(locking.LockError):
                    self.control().run(CALLBACK, lambda: self.fail('must not run'))
            finally:
                release.set()
                worker.join(5)
            self.assertFalse(worker.is_alive())
        self.assertEqual(outcomes, [True])

    def test_ambiguous_reader_revocation_quarantines_concurrent_and_new_instances(self):
        entered, release = threading.Event(), threading.Event()
        outcomes = []

        @contextlib.contextmanager
        def uncertain_reader():
            yield self.fixture
            entered.set()
            if not release.wait(5):
                raise RuntimeError('timed out waiting to simulate revocation')
            raise RuntimeError('ambiguous revocation')

        self.evidence.reader_factory = uncertain_reader
        contender = self.open()
        worker = threading.Thread(target=lambda: outcomes.append(self.wrapper().submit('authenticated-token')))
        worker.start()
        try:
            self.assertTrue(entered.wait(5))
            intent = self.authority.read()
            self.assertEqual((intent.phase, intent.target.kind, intent.target.action),
                             ('intent', 'preflight', 'submit'))
            with mock.patch.object(contender, 'submit', side_effect=AssertionError('must not observe')) as call:
                self.assertFalse(self.wrapper(contender).submit('authenticated-token'))
                call.assert_not_called()
            with self.assertRaises(locking.LockError):
                self.control().run(CALLBACK, lambda: self.fail('callback must remain blocked'))
        finally:
            release.set()
            worker.join(5)
        self.assertFalse(worker.is_alive())
        self.assertEqual(outcomes, [False])
        self.assertEqual(self.authority.read(), intent)

        # A fresh controller and evidence instance still see the same intent.
        # This fake authority models neither independent custody nor remote drain.
        restarted = self.open()
        with mock.patch.object(restarted, 'submit', side_effect=AssertionError('must not observe')) as call:
            self.assertFalse(self.wrapper(restarted).submit('authenticated-token'))
            call.assert_not_called()
        with self.assertRaises(checkpoint.CheckpointError):
            self.control().run(CALLBACK, lambda: self.fail('callback must remain blocked'))
        self.assertEqual(self.authority.read(), intent)

    def test_running_callback_blocks_preflight(self):
        entered, release = threading.Event(), threading.Event()
        failures = []
        def action():
            entered.set()
            if not release.wait(5):
                raise RuntimeError('timed out')
        def callback():
            try:
                self.control().run(CALLBACK, action)
            except Exception as exc:
                failures.append(exc)
        worker = threading.Thread(target=callback)
        worker.start()
        try:
            self.assertTrue(entered.wait(5))
            with mock.patch.object(self.evidence, 'matches', side_effect=AssertionError('must not observe')) as call:
                self.assertFalse(self.wrapper(self.open()).matches(self.fixture.snapshot))
                call.assert_not_called()
        finally:
            release.set()
            worker.join(5)
        self.assertFalse(worker.is_alive())
        self.assertEqual(failures, [])


if __name__ == '__main__':
    unittest.main()
