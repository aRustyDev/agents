"""Local state-machine tests, not a GitHub or authority qualification."""
from dataclasses import replace
from pathlib import Path
import sys
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release-protection'))
import experimental_checkpoint as checkpoint
import experimental_send_gate as gate


class FakeAuthority:
    """In-memory atomic CAS; neither independent nor rollback-resistant."""
    def __init__(self, record):
        self.record = record
        self.lock = threading.Lock()
        self.after_read = None
        self.lost_response = False

    def read(self):
        with self.lock:
            current = self.record
        if self.after_read:
            self.after_read()
        return current

    def compare_and_swap(self, expected, replacement):
        with self.lock:
            if self.record != expected:
                return False
            self.record = replacement
            if self.lost_response:
                raise OSError('simulated response loss')
            return True


class SendGateTests(unittest.TestCase):
    def setUp(self):
        self.target = checkpoint.Target('callback', 101, 'release', 'approve',
                                        run_id=42, attempt=1, deployment_id=8, protected_job_id=9)
        self.intent = checkpoint.Record('a' * 64, 3, 'intent', 'b' * 64, 'c' * 32, self.target)
        self.authority = FakeAuthority(gate.GateRecord(self.intent, 4, 'prepared'))
        self.control = gate.PreparedSendGate(self.authority, self.intent)

    def test_started_claim_pins_intent_and_permanently_blocks_recovery(self):
        claimed = self.control.claim_started()
        self.assertEqual(claimed.intent.target, self.target)
        self.assertEqual(self.authority.read().phase, 'send_started')
        with self.assertRaises(gate.SendGateError):
            self.control.recover_unsent()
        with self.assertRaises(gate.SendGateError):
            self.control.claim_started()

    def test_send_is_hard_disabled_before_authority_and_action(self):
        def unavailable():
            self.fail('must not read authority')
        self.authority.read = unavailable
        with self.assertRaises(gate.SendGateError):
            self.control.send(lambda target: self.fail('must not execute action'))

    def test_unsent_claim_blocks_late_worker_using_same_intent(self):
        observed = threading.Event()
        resume = threading.Event()
        sends = []
        errors = []
        def after_read():
            if threading.current_thread().name == 'sender':
                observed.set()
                if not resume.wait(5):
                    raise RuntimeError('sender not resumed')
        self.authority.after_read = after_read
        def send():
            try:
                self.control.claim_started()
                sends.append('simulated send')
            except gate.SendGateError as exc:
                errors.append(exc)
        worker = threading.Thread(target=send, name='sender')
        worker.start()
        self.assertTrue(observed.wait(5))
        try:
            result = self.control.recover_unsent()
            self.assertEqual(result.phase, 'recovered_unsent')
        finally:
            resume.set()
            worker.join(5)
        self.assertFalse(worker.is_alive())
        self.assertEqual(sends, [])
        self.assertEqual(len(errors), 1)

    def test_started_claim_defeats_stale_concurrent_recovery(self):
        observed = threading.Event()
        resume = threading.Event()
        recoveries = []
        errors = []
        def after_read():
            if threading.current_thread().name == 'recovery':
                observed.set()
                if not resume.wait(5):
                    raise RuntimeError('recovery not resumed')
        self.authority.after_read = after_read
        def recover():
            try:
                recoveries.append(self.control.recover_unsent())
            except gate.SendGateError as exc:
                errors.append(exc)
        worker = threading.Thread(target=recover, name='recovery')
        worker.start()
        self.assertTrue(observed.wait(5))
        try:
            self.assertEqual(self.control.claim_started().phase, 'send_started')
        finally:
            resume.set()
            worker.join(5)
        self.assertFalse(worker.is_alive())
        self.assertEqual(recoveries, [])
        self.assertEqual(len(errors), 1)
        self.assertEqual(self.authority.read().phase, 'send_started')

    def test_lost_started_claim_reply_never_sends_or_recovers(self):
        self.authority.lost_response = True
        with self.assertRaises(gate.SendGateError):
            self.control.claim_started()
        self.assertEqual(self.authority.read().phase, 'send_started')
        with self.assertRaises(gate.SendGateError):
            self.control.recover_unsent()

    def test_started_claim_is_never_treated_as_unsent(self):
        self.control.claim_started()
        self.assertEqual(self.authority.read().phase, 'send_started')
        with self.assertRaises(gate.SendGateError):
            self.control.recover_unsent()

    def test_separate_gate_authorities_do_not_fence_one_another(self):
        # Counterexample: the identical prepared state in a second authority
        # is not a shared journal. Recovery on one cannot stop the other.
        other_authority = FakeAuthority(gate.GateRecord(self.intent, 4, 'prepared'))
        other = gate.PreparedSendGate(other_authority, self.intent)
        recovered = self.control.recover_unsent()
        started = other.claim_started()
        self.assertEqual(recovered.phase, 'recovered_unsent')
        self.assertEqual(started.intent.target, self.target)
        self.assertEqual(other_authority.read().phase, 'send_started')

    def test_monotonic_revision_alone_cannot_prevent_authority_reset(self):
        # Counterexample: an authority which recreates prepared at a later
        # revision enables a send even after unsent recovery succeeded.
        completed = self.control.recover_unsent()
        self.authority.record = gate.GateRecord(self.intent, completed.revision + 1, 'prepared')
        self.assertEqual(self.control.claim_started().intent.target, self.target)

    def test_changed_operation_target_and_generation_never_send(self):
        cases = [replace(self.intent, operation='d' * 32),
                 replace(self.intent, generation=4),
                 replace(self.intent, target=replace(self.target, attempt=2))]
        for other in cases:
            with self.subTest(other=other):
                self.authority.record = gate.GateRecord(other, 4, 'prepared')
                with self.assertRaises(gate.SendGateError):
                    self.control.claim_started()

    def test_invalid_state_revision_and_non_boolean_cas_fail_closed(self):
        for record in (gate.GateRecord(self.intent, -1, 'prepared'),
                       gate.GateRecord(self.intent, 2**63 - 2, 'prepared'),
                       gate.GateRecord(self.intent, 4, 'unknown')):
            self.authority.record = record
            with self.assertRaises(gate.SendGateError):
                self.control.claim_started()
        self.authority.record = gate.GateRecord(self.intent, 4, 'prepared')
        self.authority.compare_and_swap = lambda expected, candidate: 1
        with self.assertRaises(gate.SendGateError):
            self.control.claim_started()

    def test_authority_read_failure_is_sanitized_and_never_sends(self):
        def fail():
            raise OSError('sensitive diagnostic')
        self.authority.read = fail
        with self.assertRaises(gate.SendGateError) as caught:
            self.control.claim_started()
        self.assertNotIn('sensitive diagnostic', str(caught.exception))


if __name__ == '__main__':
    unittest.main()
