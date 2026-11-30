import sys
import threading
import unittest
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release-protection'))
import experimental_blob_authority as blob
import experimental_checkpoint as cp

DOMAIN = 'a' * 64
TARGET = cp.Target('callback', 101, 'release', 'approve', 42, 1, 100, 6)
SETTLED = cp.Record(DOMAIN, 1, 'settled', 'b' * 64)
INTENT = cp.Record(DOMAIN, 2, 'intent', SETTLED.digest, 'c' * 32, TARGET)


class FakeBlob:
    """Model primary reads and atomic If-Match only; not an Azure emulator."""
    def __init__(self):
        self.lock = threading.Lock()
        self.body = blob._encode(SETTLED)
        self.version = 1
        self.requests = []
        self.lose_response = False

    def get(self):
        with self.lock:
            return 200, f'"{self.version}"', self.body

    def put(self, body, *, if_match):
        with self.lock:
            self.requests.append((body, if_match))
            if if_match != f'"{self.version}"':
                return 412
            self.body = body
            self.version += 1
            if self.lose_response:
                raise OSError('simulated lost write response')
            return 201


class BlobAuthorityTests(unittest.TestCase):
    def setUp(self):
        self.transport = FakeBlob()
        self.authority = blob.BlobAuthority(self.transport, DOMAIN, repository_id=101)

    def test_read_and_valid_intent_use_exact_etag(self):
        self.assertEqual(self.authority.read(), SETTLED)
        self.assertTrue(self.authority.compare_and_swap(SETTLED, INTENT))
        self.assertEqual(self.transport.requests, [(blob._encode(INTENT), '"1"')])
        self.assertEqual(self.authority.read(), INTENT)
        self.assertTrue(self.authority.compare_and_swap(INTENT, cp.Record(DOMAIN, 3, 'settled', 'd' * 64)))

    def test_version_one_and_targetless_intents_are_rejected_without_writes(self):
        # Older anchors cannot identify effects and must never be migrated by
        # the controller. Independently review prior state before replacement.
        legacy = b'{"digest":"' + b'b' * 64 + b'","domain":"' + b'a' * 64 + b'","generation":1,"operation":null,"phase":"settled"}'
        self.transport.body = legacy
        with self.assertRaises(blob.BlobAuthorityError):
            self.authority.read()
        with self.assertRaises(blob.BlobAuthorityError):
            self.authority.compare_and_swap(SETTLED, INTENT)
        self.assertEqual(self.transport.requests, [])
        with self.assertRaises(cp.CheckpointError):
            blob._encode(cp.Record(DOMAIN, 2, 'intent', SETTLED.digest, 'c' * 32))

    def test_encoded_target_preserves_full_nonsecret_identity(self):
        body = blob._encode(INTENT)
        self.assertEqual(blob._decode(body), INTENT)
        self.assertNotIn(b'token', body)
        self.assertIn(b'"deployment_id":100', body)
        self.assertIn(b'"protected_job_id":6', body)

    def test_stale_expected_never_writes(self):
        self.assertTrue(self.authority.compare_and_swap(SETTLED, INTENT))
        self.assertFalse(self.authority.compare_and_swap(SETTLED, INTENT))
        self.assertEqual(len(self.transport.requests), 1)

    def test_standalone_authority_rejects_other_repository_before_read_or_write(self):
        other = replace(INTENT, target=replace(TARGET, repository_id=102))
        self.transport.get = lambda: self.fail('transport must not be read')
        with self.assertRaises(blob.BlobAuthorityError):
            self.authority.compare_and_swap(SETTLED, other)
        self.assertEqual(self.transport.requests, [])
        for bad in (None, 0, True, -1, '101'):
            with self.subTest(repository_id=bad), self.assertRaises(blob.BlobAuthorityError):
                blob.BlobAuthority(self.transport, DOMAIN, repository_id=bad)

    def test_standalone_authority_rejects_existing_foreign_intent(self):
        self.transport.body = blob._encode(replace(INTENT, target=replace(TARGET, repository_id=102)))
        with self.assertRaises(blob.BlobAuthorityError):
            self.authority.read()

    def test_competing_cas_only_one_wins(self):
        barrier = threading.Barrier(2)
        original_get = self.transport.get
        def racing_get():
            result = original_get()
            barrier.wait(timeout=5)
            return result
        self.transport.get = racing_get
        results = []
        def worker(operation):
            replacement = cp.Record(DOMAIN, 2, 'intent', SETTLED.digest, operation, TARGET)
            results.append(self.authority.compare_and_swap(SETTLED, replacement))
        workers = [threading.Thread(target=worker, args=(operation,))
                   for operation in ('c' * 32, 'd' * 32)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join(timeout=5)
            self.assertFalse(worker.is_alive())
        self.assertCountEqual(results, [True, False])
        self.assertEqual(len(self.transport.requests), 2)
        self.assertNotEqual(self.transport.requests[0][0], self.transport.requests[1][0])

    def test_precondition_failure_attempts_one_put_and_never_runs_action(self):
        local = (b'queue', b'sequencer')
        self.transport.body = blob._encode(cp.Record(DOMAIN, 1, 'settled', cp.snapshot_digest(local)))
        def reject(body, *, if_match):
            self.transport.requests.append((body, if_match))
            return 412
        self.transport.put = reject
        control = cp.Checkpoint(self.authority, lambda: local, DOMAIN, repository_id=101)
        with self.assertRaises(cp.CheckpointError):
            control.run(TARGET, lambda: self.fail('failed CAS must not run action'))
        self.assertEqual(len(self.transport.requests), 1)

    def test_get_failure_never_attempts_a_write(self):
        def unavailable():
            raise OSError('simulated read failure')
        self.transport.get = unavailable
        with self.assertRaises(OSError):
            self.authority.read()
        with self.assertRaises(OSError):
            self.authority.compare_and_swap(SETTLED, INTENT)
        self.assertEqual(self.transport.requests, [])

    def test_lost_settlement_reply_never_retries(self):
        local = (b'queue', b'sequencer')
        intent = cp.Record(DOMAIN, 2, 'intent', cp.snapshot_digest(local), 'c' * 32, TARGET)
        self.transport.body = blob._encode(intent)
        self.transport.lose_response = True
        control = cp.Checkpoint(self.authority, lambda: local, DOMAIN, repository_id=101)
        class TestVerifier:
            def verify(self, record, digest, evidence):
                if (record, digest, evidence) != (intent, cp.snapshot_digest(local), 'reviewed'):
                    raise cp.CheckpointError('simulated evidence rejected')
        # A fake verifier models the boundary; it proves neither quiescence nor
        # GitHub settlement. The CAS is committed before its reply is lost.
        with self.assertRaises(OSError):
            control.recover(intent, 'reviewed', TestVerifier())
        self.assertEqual(len(self.transport.requests), 1)
        self.assertEqual(self.authority.read().phase, 'settled')
        with self.assertRaises(cp.CheckpointError):
            control.recover(intent, 'reviewed', TestVerifier())
        self.assertEqual(len(self.transport.requests), 1)

    def test_lost_write_reply_never_retries_or_runs_action(self):
        self.transport.lose_response = True
        local = (b'queue', b'sequencer')
        expected = cp.Record(DOMAIN, 5, 'settled', cp.snapshot_digest(local))
        self.transport.body = blob._encode(expected)
        control = cp.Checkpoint(self.authority, lambda: local, DOMAIN, repository_id=101)
        with self.assertRaises(OSError):
            control.run(TARGET, lambda: self.fail('must not run after an uncertain reply'))
        self.assertEqual(len(self.transport.requests), 1)
        self.assertEqual(self.authority.read().phase, 'intent')
        with self.assertRaises(cp.CheckpointError):
            control.run(TARGET, lambda: self.fail('intent still blocks'))

    def test_invalid_transitions_and_domain_never_write(self):
        bad = [
            cp.Record(DOMAIN, 1, 'intent', SETTLED.digest, 'c' * 32, TARGET),
            cp.Record(DOMAIN, 3, 'intent', SETTLED.digest, 'c' * 32, TARGET),
            cp.Record(DOMAIN, 2, 'settled', SETTLED.digest),
            cp.Record(DOMAIN, 2, 'intent', 'd' * 64, 'c' * 32, TARGET),
            cp.Record('d' * 64, 2, 'intent', SETTLED.digest, 'c' * 32, TARGET),
        ]
        for replacement in bad:
            with self.subTest(replacement=replacement), self.assertRaises(cp.CheckpointError):
                self.authority.compare_and_swap(SETTLED, replacement)
        self.assertEqual(self.transport.requests, [])

    def test_invalid_or_missing_head_and_etag_fail_closed(self):
        responses = [
            (404, '"1"', blob._encode(SETTLED)),
            (200, 'W/"1"', blob._encode(SETTLED)),
            (200, '*', blob._encode(SETTLED)),
            (200, '"1"', b'{}'),
            (200, '"1"', blob._encode(cp.Record('f' * 64, 1, 'settled', 'b' * 64))),
            (200, '"1"', b'{"domain":1,"domain":2}'),
            (200, '"1"', b'x' * 1025),
        ]
        for response in responses:
            with self.subTest(response=response[:2]):
                self.transport.get = lambda: response
                with self.assertRaises(blob.BlobAuthorityError):
                    self.authority.compare_and_swap(SETTLED, INTENT)
        self.assertEqual(self.transport.requests, [])

    def test_unexpected_write_status_is_ambiguous_not_success(self):
        for status in (200, 202, 204, 400, 409, 500, True):
            with self.subTest(status=status):
                self.transport.put = lambda body, *, if_match: status
                with self.assertRaises(blob.BlobAuthorityError):
                    self.authority.compare_and_swap(SETTLED, INTENT)


if __name__ == '__main__':
    unittest.main()
