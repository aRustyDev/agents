import sys
import threading
import unittest
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release-protection'))
import experimental_checkpoint as cp

DOMAIN = 'a' * 64
TARGET = cp.Target('callback', 101, 'release', 'approve', 42, 1, 100, 6)


class FakeAuthority:
    """Deterministic simulator only; it offers no actual rollback resistance."""
    def __init__(self, record):
        self.record = record
        self.lock = threading.Lock()
        self.raise_after_cas = False

    def read(self):
        with self.lock:
            return self.record

    def compare_and_swap(self, expected, replacement):
        with self.lock:
            if self.record != expected:
                return False
            self.record = replacement
            if self.raise_after_cas:
                raise OSError('simulated lost response after commit')
            return True


class Verifier:
    def __init__(self, expected, digest, evidence):
        self.expected, self.digest, self.evidence = expected, digest, evidence

    def verify(self, record, digest, evidence):
        if (record, digest, evidence) != (self.expected, self.digest, self.evidence):
            raise cp.CheckpointError('evidence rejected')


class CheckpointTests(unittest.TestCase):
    def setUp(self):
        self.parts = [b'queue-before', b'sequencer-before']
        self.authority = FakeAuthority(cp.Record(DOMAIN, 1, 'settled', cp.snapshot_digest(tuple(self.parts))))
        self.control = cp.Checkpoint(self.authority, lambda: tuple(self.parts), DOMAIN, repository_id=101)

    def verifier(self, record):
        return Verifier(record, cp.snapshot_digest(tuple(self.parts)), 'independently verified')

    def test_target_is_reserved_before_action_and_bound_to_recovery(self):
        observed = []
        self.control.run(TARGET, lambda: observed.append(self.authority.read()))
        intent = observed[0]
        self.assertEqual(intent.target, TARGET)
        self.assertEqual(intent.phase, 'intent')
        different = replace(intent, target=replace(TARGET, protected_job_id=999))
        with self.assertRaises(cp.CheckpointError):
            self.control.recover(different, 'independently verified', self.verifier(different))
        self.assertEqual(self.authority.read(), intent)
        self.control.recover(intent, 'independently verified', self.verifier(intent))
        # Current-head storage no longer contains the target after settlement.
        # A real authority must preserve independent immutable intent history.
        self.assertIsNone(self.authority.read().target)

    def test_variable_operation_records_before_and_after(self):
        target = cp.Target('repository_variable', 101, 'RELEASE_ENABLED', 'set_false', before='true')
        self.control.run(target, lambda: None)
        self.assertEqual(self.authority.read().target, target)

    def test_bad_or_missing_targets_do_not_reserve_or_call_action(self):
        invalid = [None, 'callback', replace(TARGET, repository_id=True), replace(TARGET, run_id=None),
                   replace(TARGET, attempt=0), replace(TARGET, deployment_id=-1),
                   replace(TARGET, protected_job_id=None), replace(TARGET, action='other'),
                   replace(TARGET, resource='release\nsecret'), replace(TARGET, before='true'),
                   cp.Target('repository_variable', 101, 'RELEASE_ENABLED', 'set_false'),
                   cp.Target('repository_variable', 101, 'bad-var', 'set_false', before='true'),
                   cp.Target('repository_variable', 101, 'RELEASE_ENABLED', 'set_false', run_id=1, before='true'),
                   cp.Target('unknown', 101, 'release', 'approve')]
        initial = self.authority.read()
        for target in invalid:
            with self.subTest(target=target), self.assertRaises(cp.CheckpointError):
                self.control.run(target, lambda: self.fail('invalid target invoked action'))
            self.assertEqual(self.authority.read(), initial)

    def test_pinned_repository_mismatch_denies_before_authority_access(self):
        other = replace(TARGET, repository_id=102)
        self.authority.read = lambda: self.fail('authority must not be read')
        with self.assertRaises(cp.CheckpointError):
            self.control.run(other, lambda: self.fail('action must not run'))
        forged = cp.Record(DOMAIN, 2, 'intent', 'b' * 64, 'c' * 32, other)
        with self.assertRaises(cp.CheckpointError):
            self.control.recover(forged, None, None)
        for bad in (None, 0, True, -1, '101'):
            with self.subTest(repository_id=bad), self.assertRaises(cp.CheckpointError):
                cp.Checkpoint(self.authority, lambda: tuple(self.parts), DOMAIN, repository_id=bad)

    def test_success_stays_frozen_until_verified_recovery(self):
        self.control.run(TARGET, lambda: self.parts.__setitem__(0, b'queue-after'))
        intent = self.authority.read()
        self.assertEqual((intent.phase, intent.generation), ('intent', 2))
        with self.assertRaises(cp.CheckpointError):
            self.control.run(TARGET, lambda: self.fail('must not run'))
        self.control.recover(intent, 'independently verified', self.verifier(intent))
        self.assertEqual(self.authority.read().generation, 3)
        self.assertEqual(self.control.run(TARGET, lambda: 'ok'), 'ok')

    def test_restored_snapshots_or_wrong_domain_are_rejected(self):
        old = tuple(self.parts)
        self.control.run(TARGET, lambda: self.parts.__setitem__(1, b'sequencer-after'))
        intent = self.authority.read()
        self.control.recover(intent, 'independently verified', self.verifier(intent))
        self.parts[:] = old
        with self.assertRaises(cp.CheckpointError):
            self.control.run(TARGET, lambda: self.fail('restored state accepted'))
        with self.assertRaises(cp.CheckpointError):
            cp.Checkpoint(self.authority, lambda: tuple(self.parts), 'b' * 64, repository_id=101).run(TARGET, lambda: None)

    def test_lost_reservation_response_cannot_run_action(self):
        self.authority.raise_after_cas = True
        with self.assertRaises(OSError):
            self.control.run(TARGET, lambda: self.fail('unknown reservation must not run'))
        self.assertEqual(self.authority.read().phase, 'intent')
        self.authority.raise_after_cas = False
        with self.assertRaises(cp.CheckpointError):
            self.control.run(TARGET, lambda: self.fail('intent must block'))

    def test_action_exception_keeps_intent_across_new_controller(self):
        def fail():
            self.parts[0] = b'partially-updated'
            raise OSError('external outcome unknown')
        with self.assertRaises(OSError):
            self.control.run(TARGET, fail)
        restarted = cp.Checkpoint(self.authority, lambda: tuple(self.parts), DOMAIN, repository_id=101)
        with self.assertRaises(cp.CheckpointError):
            restarted.run(TARGET, lambda: self.fail('uncertainty must block'))

    def test_recovery_requires_bound_evidence_and_current_revision(self):
        self.control.run(TARGET, lambda: None)
        intent = self.authority.read()
        with self.assertRaises(cp.CheckpointError):
            self.control.recover(intent, 'wrong', self.verifier(intent))
        with self.assertRaises(cp.CheckpointError):
            self.control.recover(cp.Record(DOMAIN, 99, 'intent', intent.digest, intent.operation, intent.target),
                                 'independently verified', self.verifier(intent))
        self.assertEqual(self.authority.read(), intent)
        self.control.recover(intent, 'independently verified', self.verifier(intent))
        with self.assertRaises(cp.CheckpointError):
            self.control.recover(intent, 'independently verified', self.verifier(intent))

    def test_indeterminate_recovery_is_safe_only_after_verifier(self):
        self.control.run(TARGET, lambda: None)
        intent = self.authority.read()
        self.authority.raise_after_cas = True
        with self.assertRaises(OSError):
            self.control.recover(intent, 'independently verified', self.verifier(intent))
        self.assertEqual(self.authority.read().phase, 'settled')
        self.assertEqual(self.authority.read().generation, intent.generation + 1)

    def test_concurrent_actor_cannot_pass_nonexpiring_intent(self):
        entered, release = threading.Event(), threading.Event()
        errors = []
        def action():
            entered.set()
            if not release.wait(5):
                raise RuntimeError('test timed out')
        def worker():
            try:
                self.control.run(TARGET, action)
            except Exception as exc:
                errors.append(exc)
        thread = threading.Thread(target=worker)
        thread.start()
        self.assertTrue(entered.wait(5))
        try:
            with self.assertRaises(cp.CheckpointError):
                self.control.run(TARGET, lambda: self.fail('concurrent operation'))
        finally:
            release.set()
            thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])

    def test_unqualified_noop_recovery_can_overlap_an_old_actor(self):
        # Counterexample: a no-op verifier does not establish quiescence.
        # This is an unqualified recovery dependency, not a valid control.
        entered, release, new_action_started = threading.Event(), threading.Event(), threading.Event()
        errors = []

        def old_action():
            entered.set()
            if not release.wait(5):
                raise RuntimeError('test timed out')

        def old_worker():
            try:
                self.control.run(TARGET, old_action)
            except Exception as exc:
                errors.append(exc)

        class UnqualifiedNoopVerifier:
            def verify(self, record, digest, evidence):
                pass

        thread = threading.Thread(target=old_worker)
        thread.start()
        try:
            self.assertTrue(entered.wait(5))
            intent = self.authority.read()
            self.control.recover(intent, None, UnqualifiedNoopVerifier())
            self.control.run(TARGET, new_action_started.set)
            self.assertTrue(new_action_started.is_set())
            self.assertTrue(thread.is_alive(), 'old actor should still be running')
        finally:
            release.set()
            thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])

    def test_competing_cas_only_allows_one_actor_to_start(self):
        barrier = threading.Barrier(2)
        outcomes = []
        def snapshot():
            value = tuple(self.parts)
            barrier.wait(5)
            return value
        def run():
            try:
                cp.Checkpoint(self.authority, snapshot, DOMAIN, repository_id=101).run(TARGET, lambda: outcomes.append('ran'))
            except cp.CheckpointError:
                outcomes.append('blocked')
        threads = [threading.Thread(target=run) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(5)
            self.assertFalse(thread.is_alive())
        self.assertCountEqual(outcomes, ['ran', 'blocked'])

    def test_reservation_failure_before_commit_cannot_run_action(self):
        def unavailable(*args):
            raise OSError('simulated request not received')
        self.authority.compare_and_swap = unavailable
        with self.assertRaises(OSError):
            self.control.run(TARGET, lambda: self.fail('no reservation'))
        self.assertEqual(self.authority.read().phase, 'settled')

    def test_boolean_verifier_is_not_accepted(self):
        self.control.run(TARGET, lambda: None)
        intent = self.authority.read()
        class BooleanVerifier:
            def verify(self, *args):
                return True
        with self.assertRaises(cp.CheckpointError):
            self.control.recover(intent, None, BooleanVerifier())
        self.assertEqual(self.authority.read(), intent)

    def test_invalid_records_and_snapshot_framing(self):
        self.authority.record = None
        with self.assertRaises(cp.CheckpointError):
            self.control.run(TARGET, lambda: self.fail('missing anchor'))
        with self.assertRaises(cp.CheckpointError):
            cp.snapshot_digest((b'one', 'two'))
        self.assertNotEqual(cp.snapshot_digest((b'a', b'bc')), cp.snapshot_digest((b'ab', b'c')))


if __name__ == '__main__':
    unittest.main()
