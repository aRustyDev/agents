import copy
import importlib.util
import json
from pathlib import Path
import sys
import threading
import unittest


ASSETS = Path(__file__).resolve().parents[1] / 'assets/release-protection'
sys.path.insert(0, str(ASSETS))
import experimental_fixed_genesis_model as model

spec = importlib.util.spec_from_file_location('fixture_enrollment_model_test',
                                               ASSETS / 'infrastructure/prepare_fixture_enrollment.py')
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':')).encode('ascii')


class FixedGenesisModelTests(unittest.TestCase):
    def setUp(self):
        account = '123456789012'
        runtime = f'arn:aws:iam::{account}:role/runtime-fixture'
        initializer = f'arn:aws:iam::{account}:role/initializer-fixture'
        template = json.loads((ASSETS / 'infrastructure/journal-foundation.json').read_text())
        policy = template['Resources']['JournalTable']['Properties']['ResourcePolicy']['PolicyDocument']
        policy['Statement'][0]['Condition']['ArnNotEquals']['aws:PrincipalArn'] = runtime
        _, self.transaction, _, _ = fixture.prepare(
            table_arn=f'arn:aws:dynamodb:us-east-1:{account}:table/fixture-table',
            table_id='aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee', region='us-east-1',
            incarnation='a' * 64, domain='b' * 64, repository_id=123,
            snapshot_digest='c' * 64, runtime_role=runtime, initializer_role=initializer,
            installed_policy=policy)
        self.request = canonical(self.transaction)
        puts = [item['Put']['Item'] for item in self.transaction['TransactItems']]
        self.head, self.entry = (canonical(item) for item in puts)
        self.server = model.FixedGenesisModel(self.request, self.head, self.entry)

    def test_changed_transactions_are_rejected_before_storage(self):
        variants = []
        changed = copy.deepcopy(self.transaction)
        changed['TransactItems'][0]['Put']['ConditionExpression'] = 'attribute_exists(#pk)'
        variants.append(canonical(changed))
        changed = copy.deepcopy(self.transaction)
        changed['TransactItems'][1]['Put']['Item']['data']['B'] = 'c3Vib3JkaW5hdGU='
        variants.append(canonical(changed))
        variants.extend([self.request + b' ', b'', None])
        for request in variants:
            with self.subTest(request=request), self.assertRaises(model.ModelError):
                self.server.submit(request)
        self.assertEqual(self.server.fixture_rows(), {})
        self.assertFalse(self.server.observe_genesis())

    def test_malformed_pinned_request_and_mismatched_rows_are_rejected(self):
        variants = []
        for mutation in ('extra', 'condition', 'table', 'head', 'entry'):
            changed = copy.deepcopy(self.transaction)
            puts = changed['TransactItems']
            if mutation == 'extra': changed['extra'] = True
            elif mutation == 'condition': puts[0]['Put']['ConditionExpression'] = 'attribute_exists(#pk)'
            elif mutation == 'table': puts[1]['Put']['TableName'] += '-other'
            elif mutation == 'head': puts[0]['Put']['Item']['revision'] = {'N': '2'}
            else: puts[1]['Put']['Item']['data']['B'] = 'Y29ycnVwdA=='
            variants.append(canonical(changed))
        for request in variants:
            with self.subTest(request=request), self.assertRaises(model.ModelError):
                model.FixedGenesisModel(request, self.head, self.entry)
        with self.assertRaises(model.ModelError):
            model.FixedGenesisModel(self.request, b'wrong-head', self.entry)

    def test_concurrent_duplicates_have_one_atomic_winner(self):
        ready = threading.Barrier(2)
        results = []
        def worker():
            ready.wait(timeout=5)
            results.append(self.server.submit(self.request))
        workers = [threading.Thread(target=worker) for _ in range(2)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join(timeout=5)
            self.assertFalse(worker.is_alive())
        self.assertCountEqual(results, [True, False])
        self.assertTrue(self.server.observe_genesis())

    def test_lost_reply_requires_atomic_exact_pair_observation(self):
        self.server.submit(self.request)  # Model a commit whose reply was lost.
        self.assertTrue(self.server.observe_genesis())
        # An incomplete pair is never accepted as a known committed genesis.
        with self.server._lock:
            del self.server._rows['entry0']
        self.assertFalse(self.server.observe_genesis())
        self.assertFalse(self.server.submit(self.request))

    def test_each_partial_state_blocks_both_puts_without_changing_surviving_row(self):
        # Either surviving row must make the *whole* conditional transaction
        # fail. A missing row alone must never trigger repair or re-enrollment.
        for missing in ('head', 'entry0'):
            with self.subTest(missing=missing):
                server = model.FixedGenesisModel(self.request, self.head, self.entry)
                self.assertTrue(server.submit(self.request))
                with server._lock:
                    del server._rows[missing]
                before = server.fixture_rows()
                self.assertFalse(server.observe_genesis())
                self.assertFalse(server.submit(self.request))
                self.assertEqual(server.fixture_rows(), before)

    def test_exact_pair_alone_does_not_validate_complete_history(self):
        # Counterexample: even an atomic pair read does not discover an extra
        # unauthorized row. A real controller must independently verify the
        # complete current history and protect the journal from direct writes.
        self.assertTrue(self.server.submit(self.request))
        with self.server._lock:
            self.server._rows['unexpected'] = b'not-reviewed'
        self.assertTrue(self.server.observe_genesis())
        self.assertIn('unexpected', self.server.fixture_rows())

    def test_late_duplicate_cannot_reset_advanced_head(self):
        ready, release = threading.Event(), threading.Event()
        results = []
        def stale_sender():
            ready.set()
            if release.wait(timeout=5):
                results.append(self.server.submit(self.request))
        worker = threading.Thread(target=stale_sender)
        worker.start()
        self.assertTrue(ready.wait(timeout=5))
        try:
            self.assertTrue(self.server.submit(self.request))
            self.server.advance_fixture(b'advanced-head', b'next-entry')
            advanced = self.server.fixture_rows()
        finally:
            release.set()
            worker.join(timeout=5)
        self.assertFalse(worker.is_alive())
        self.assertEqual(results, [False])
        self.assertEqual(self.server.fixture_rows(), advanced)
        self.assertEqual(advanced['head'], b'advanced-head')
        self.assertFalse(self.server.observe_genesis())
        with self.assertRaises(model.ModelError):
            self.server.advance_fixture(b'reset-head', b'another-entry')


if __name__ == '__main__':
    unittest.main()
