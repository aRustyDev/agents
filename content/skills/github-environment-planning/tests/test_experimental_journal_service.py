from dataclasses import asdict, replace
import json
from pathlib import Path
import sys
import threading
import unittest
from unittest import mock

ASSETS = Path(__file__).resolve().parents[1] / 'assets/release-protection'
sys.path.insert(0, str(ASSETS))
import experimental_blob_authority as blob
import experimental_checkpoint as checkpoint
import experimental_history_authority as history
import experimental_journal_service as service


class FakeJournal:
    """A process-local simulator; it is not an independent authority."""
    def __init__(self, genesis):
        self.entries = [history.enrollment_entry(genesis)]
        self.lock = threading.Lock()
        self.fail_after_append = False
        self.reads = 0
        self.appends = 0

    def read(self):
        with self.lock:
            self.reads += 1
            return len(self.entries), tuple(self.entries)

    def append(self, revision, entry):
        with self.lock:
            self.appends += 1
            if revision != len(self.entries):
                return False
            self.entries.append(entry)
            if self.fail_after_append:
                raise OSError('sensitive token must not be printed')
            return True


class JournalServiceTests(unittest.TestCase):
    def setUp(self):
        self.domain = 'a' * 64
        self.genesis = checkpoint.Record(self.domain, 0, 'settled', 'b' * 64)
        self.target = checkpoint.Target('callback', 101, 'release', 'approve', run_id=7, attempt=1,
                                        deployment_id=8, protected_job_id=9)
        self.journal = FakeJournal(self.genesis)
        self.authority = history.HistoryAuthority(self.journal, self.domain, repository_id=101)
        self.server = service.DenyRecoveryJournalService(
            self.authority, domain=self.domain, repository_id=101,
            readers=frozenset({'controller', 'auditor'}), reservers=frozenset({'controller'}),
            allowed_environments=frozenset({'release'}), allowed_variables=frozenset({'RELEASE_ENABLED'}))
        self.controller = service.ServerPrincipal('controller')
        self.auditor = service.ServerPrincipal('auditor')

    @staticmethod
    def wire(value):
        return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()

    def reserve_request(self, *, expected=None, target=None):
        expected = self.genesis if expected is None else expected
        target = self.target if target is None else target
        return self.wire({'operation': 'reserve', 'expected': json.loads(blob._encode(expected)),
                          'target': asdict(target)})

    def test_read_and_server_constructed_reservation(self):
        response = json.loads(self.server.dispatch(self.auditor, self.wire({'operation': 'read'})))
        self.assertEqual(blob._decode(self.wire(response['record'])), self.genesis)
        with mock.patch.object(service.secrets, 'token_hex', return_value='f' * 32):
            response = json.loads(self.server.dispatch(self.controller, self.reserve_request()))
        self.assertTrue(response['reserved'])
        record = blob._decode(self.wire(response['record']))
        self.assertEqual((record.domain, record.generation, record.phase, record.digest, record.operation, record.target),
                         (self.domain, 1, 'intent', self.genesis.digest, 'f' * 32, self.target))
        self.assertEqual(self.authority.read(), record)
        history_response = json.loads(self.server.dispatch(self.auditor, self.wire({'operation': 'history'})))
        self.assertEqual(len(history_response['entries']), 2)
        self.assertEqual(blob._decode(self.wire(history_response['entries'][-1]['record'])), record)
        self.assertIsNone(history_response['entries'][-1]['recovery'])
        self.assertFalse(json.loads(self.server.dispatch(self.controller, self.reserve_request()))['reserved'])

    def test_untrusted_identity_and_reserved_fields_are_rejected(self):
        invalid = [None, 'controller', {'identity': 'controller'}, service.ServerPrincipal('other')]
        for principal in invalid:
            with self.subTest(principal=principal), self.assertRaises(service.ServiceDenied):
                self.server.dispatch(principal, self.wire({'operation': 'read'}))
        with self.assertRaises(service.ServiceDenied):
            self.server.dispatch(self.auditor, self.reserve_request())
        for key in ('principal', 'identity', 'iam_role', 'authorizer', 'replacement', 'operation_id', 'journal'):
            payload = json.loads(self.reserve_request())
            payload[key] = 'controller'
            with self.subTest(key=key), self.assertRaises(service.ServiceDenied):
                self.server.dispatch(self.controller, self.wire(payload))
        self.assertEqual((self.journal.reads, self.journal.appends), (0, 0))

    def test_allowlisted_variable_and_preflight_targets_are_reservable(self):
        targets = (checkpoint.Target('repository_variable', 101, 'RELEASE_ENABLED', 'set_true', before='false'),
                   checkpoint.Target('preflight', 101, 'preflight', 'submit'))
        for target in targets:
            with self.subTest(kind=target.kind):
                journal = FakeJournal(self.genesis)
                authority = history.HistoryAuthority(journal, self.domain, repository_id=101)
                server = service.DenyRecoveryJournalService(
                    authority, domain=self.domain, repository_id=101, readers=frozenset({'controller'}),
                    reservers=frozenset({'controller'}), allowed_environments=frozenset({'release'}),
                    allowed_variables=frozenset({'RELEASE_ENABLED'}))
                result = json.loads(server.dispatch(self.controller, self.reserve_request(target=target)))
                self.assertTrue(result['reserved'])
                self.assertEqual(authority.read().target, target)

    def test_recovery_raw_append_and_every_unknown_action_are_denied(self):
        requests = ({'operation': 'recover'}, {'operation': 'append', 'data': 'x'},
                    {'operation': 'settle'}, {'operation': 'delete'}, {'operation': 'read', 'identity': 'controller'},
                    {'operation': 'history', 'principal': 'controller'})
        for request in requests:
            with self.subTest(request=request), self.assertRaises(service.ServiceDenied):
                self.server.dispatch(self.controller, self.wire(request))
        self.assertEqual((self.journal.reads, self.journal.appends), (0, 0))

    def test_invalid_identity_target_and_noncanonical_requests_never_append(self):
        wrong_targets = (replace(self.target, repository_id=102), replace(self.target, action='other'),
                         replace(self.target, attempt=None), replace(self.target, resource='other'),
                         checkpoint.Target('repository_variable', 101, 'OTHER_VARIABLE', 'set_true', before='false'))
        for target in wrong_targets:
            with self.subTest(target=target), self.assertRaises(service.ServiceDenied):
                self.server.dispatch(self.controller, self.reserve_request(target=target))
        with self.assertRaises(service.ServiceDenied):
            self.server.dispatch(self.controller, self.reserve_request(expected=replace(self.genesis, domain='c' * 64)))
        malformed = (b'{"operation":"read","operation":"read"}', b'{ "operation": "read" }',
                     b'{}', b'x' * 8193)
        for raw in malformed:
            with self.subTest(size=len(raw)), self.assertRaises(service.ServiceDenied):
                self.server.dispatch(self.controller, raw)
        self.assertEqual(self.journal.appends, 0)
        self.assertEqual(self.journal.reads, 0)

    def test_concurrent_reservers_have_only_one_winner(self):
        barrier = threading.Barrier(2)
        results = []
        def reserve():
            barrier.wait(timeout=5)
            results.append(json.loads(self.server.dispatch(self.controller, self.reserve_request()))['reserved'])
        threads = [threading.Thread(target=reserve) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(5)
            self.assertFalse(thread.is_alive())
        self.assertEqual(sorted(results), [False, True])
        self.assertEqual(self.authority.read().phase, 'intent')

    def test_ambiguous_append_retains_intent_and_sanitizes_failure(self):
        self.journal.fail_after_append = True
        with self.assertRaises(service.ServiceDenied) as error:
            self.server.dispatch(self.controller, self.reserve_request())
        self.assertNotIn('sensitive', str(error.exception))
        self.assertEqual(self.journal.appends, 1)
        self.assertEqual(self.authority.read().phase, 'intent')
        self.assertFalse(json.loads(self.server.dispatch(self.controller, self.reserve_request()))['reserved'])
        self.assertEqual(self.journal.appends, 1)

    def test_untrusted_service_configuration_is_rejected(self):
        base = {'authority': self.authority, 'domain': self.domain, 'repository_id': 101,
                'readers': frozenset({'controller'}), 'reservers': frozenset({'controller'}),
                'allowed_environments': frozenset({'release'}),
                'allowed_variables': frozenset({'RELEASE_ENABLED'})}
        for update in ({'domain': 'd' * 64}, {'repository_id': 102}, {'readers': frozenset()},
                       {'reservers': frozenset({'another'})}, {'readers': {'controller'}},
                       {'authority': object()}, {'allowed_environments': {'release'}},
                       {'allowed_variables': frozenset({'bad-variable'})}):
            with self.subTest(update=update), self.assertRaises(service.ServiceDenied):
                service.DenyRecoveryJournalService(**{**base, **update})

    def test_oversized_history_is_rejected_without_partial_response(self):
        records = (self.genesis,) * 10000
        with mock.patch.object(self.authority, '_history', return_value=(10000, records, (None,) * 10000, '0' * 64)):
            with self.assertRaises(service.ServiceDenied):
                self.server.dispatch(self.auditor, self.wire({'operation': 'history'}))


if __name__ == '__main__':
    unittest.main()
