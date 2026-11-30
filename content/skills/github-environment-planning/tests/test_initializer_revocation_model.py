"""A local counterexample, not a statement about an AWS timing guarantee."""

import threading
import unittest


class InitializerRevocationModelTests(unittest.TestCase):
    def test_denied_new_request_does_not_settle_an_already_accepted_write(self):
        # The model allows a request to be accepted before a policy change and
        # committed afterward. The test documents why a later denial cannot by
        # itself prove that the older request is no longer in flight.
        accepted = threading.Event()
        release = threading.Event()
        lock = threading.Lock()
        table = {'head': b'genesis'}
        access = {'allowed': True}
        failures = []

        def request(value, *, pause=False):
            with lock:
                if not access['allowed']:
                    return False
            if pause:
                accepted.set()
                if not release.wait(5):
                    raise RuntimeError('test did not release accepted request')
            with lock:
                table['head'] = value
            return True

        def delayed_request():
            try:
                request(b'late-write', pause=True)
            except BaseException as exc:
                failures.append(exc)

        worker = threading.Thread(target=delayed_request)
        worker.start()
        try:
            self.assertTrue(accepted.wait(5))
            with lock:
                access['allowed'] = False
            self.assertFalse(request(b'new-write'))
            self.assertEqual(table['head'], b'genesis')
        finally:
            release.set()
            worker.join(5)
        self.assertFalse(worker.is_alive())
        self.assertEqual(failures, [])
        self.assertEqual(table['head'], b'late-write')

    def test_fixed_conditional_genesis_cannot_rewrite_after_genesis_exists(self):
        # Under this narrower model every initializer request uses the same
        # atomic condition: both fixed keys must be absent. A late request can
        # only fail after those keys exist. This is not evidence that IAM or
        # any real sender is constrained to issue only that exact transaction.
        accepted = threading.Event()
        release = threading.Event()
        lock = threading.Lock()
        table = {}
        result = []
        failures = []

        def genesis(*, pause=False):
            if pause:
                accepted.set()
                if not release.wait(5):
                    raise RuntimeError('test did not release accepted request')
            with lock:
                if 'head' in table or 'entry-0' in table:
                    return False
                table.update({'head': b'genesis', 'entry-0': b'fixed-entry'})
                return True

        def delayed_request():
            try:
                result.append(genesis(pause=True))
            except BaseException as exc:
                failures.append(exc)

        worker = threading.Thread(target=delayed_request)
        worker.start()
        try:
            self.assertTrue(accepted.wait(5))
            self.assertTrue(genesis())
            with lock:
                table['head'] = b'advanced'
        finally:
            release.set()
            worker.join(5)
        self.assertFalse(worker.is_alive())
        self.assertEqual(failures, [])
        self.assertEqual(result, [False])
        self.assertEqual(table, {'head': b'advanced', 'entry-0': b'fixed-entry'})


if __name__ == '__main__':
    unittest.main()
