import json
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release-protection'))
import experimental_aws_client as aws
import experimental_blob_authority as blob
import experimental_checkpoint as checkpoint
import experimental_checkpoint_lock as checkpoint_lock
import experimental_guarded_dispatcher as guarded
import experimental_request_binding as binding
import experimental_snapshots as snapshots
import test_experimental_aws_client as client_tests
import test_experimental_snapshots as snapshot_tests


DOMAIN = 'a' * 64
TARGET = checkpoint.Target('callback', 101, 'release', 'approve', 7, 1, 8, 9)


def wire(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii')


class GuardedDispatcherTests(unittest.TestCase):
    def setUp(self):
        self.stores = snapshot_tests.SnapshotTests()
        self.stores.setUp()
        self.addCleanup(self.stores.doCleanups)
        digest = checkpoint.snapshot_digest(self.stores.read())
        self.genesis = checkpoint.Record(DOMAIN, 0, 'settled', digest)
        self.intent = checkpoint.Record(DOMAIN, 1, 'intent', digest, 'c' * 32, TARGET)
        responses = [(200, wire({'record': json.loads(blob._encode(self.genesis))})),
                     (200, wire({'reserved': True, 'record': json.loads(blob._encode(self.intent))}))]
        self.transport = guarded.FixtureTransport(responses)
        self.api = aws.JournalApiClient(region='us-east-1', account_id='123456789012', api_id='abcdefghij',
                   stage='fixture', domain=DOMAIN, repository_id=101,
                   signer=guarded.FixtureSigner(), transport=self.transport)
        self.lock = self.stores.controller(snapshot_tests.SimulatedAuthority(self.genesis), DOMAIN)
        self.repo = binding.Repository(101, 'example', 'repo', 'release', 'RELEASE_ENABLED')
        self.options = {'queue_path': self.stores.paths[0], 'sequencer_path': self.stores.paths[1],
                        'challenge_path': self.stores.paths[2], 'evidence': self.stores.preflight}
        self.dispatcher = guarded.GuardedDispatcher(self.api, self.lock, self.repo, **self.options)

    def test_production_execute_hard_denies_before_reservation_or_effect(self):
        with self.assertRaises(guarded.GuardedDispatchError):
            self.dispatcher.execute(TARGET)
        self.assertEqual(self.transport.calls, [])

    def test_simulation_checks_snapshot_under_lock_and_returns_inert_description(self):
        original = snapshots.snapshot
        def checked_snapshot(*args):
            with self.assertRaises(checkpoint_lock.LockError):
                with self.lock._exclusive():
                    pass
            return original(*args)
        with mock.patch.object(snapshots, 'snapshot', side_effect=checked_snapshot):
            intent, description = self.dispatcher.simulate(TARGET)
        self.assertEqual(intent, self.intent)
        self.assertEqual(description, {'method': 'POST', 'path': '/repos/example/repo/actions/runs/7/deployment_protection_rule',
                                       'body': {'environment_name': 'release', 'state': 'approved'}})
        self.assertEqual([call[0] for call in self.transport.calls], ['GET', 'POST'])

    def test_changed_local_state_blocks_before_reservation(self):
        self.stores.queue.enqueue('delivery', b'body', 'sig', 'event', 101, 7)
        with self.assertRaises(guarded.GuardedDispatchError):
            self.dispatcher.simulate(TARGET)
        self.assertEqual([call[0] for call in self.transport.calls], ['GET'])

    def test_unknown_reservation_reply_returns_no_description(self):
        self.transport._responses[1] = (503, b'{"error":"uncertain"}')
        with self.assertRaises(guarded.GuardedDispatchError):
            self.dispatcher.simulate(TARGET)
        self.assertEqual([call[0] for call in self.transport.calls], ['GET', 'POST'])

    def test_simulate_rejects_nonfixture_transport_and_signer(self):
        for signer, transport in ((client_tests.FakeSigner(), self.transport),
                                  (guarded.FixtureSigner(), client_tests.FakeTransport())):
            api = aws.JournalApiClient(region='us-east-1', account_id='123456789012', api_id='abcdefghij',
                        stage='fixture', domain=DOMAIN, repository_id=101, signer=signer, transport=transport)
            model = guarded.GuardedDispatcher(api, self.lock, self.repo, **self.options)
            with self.assertRaises(guarded.GuardedDispatchError):
                model.simulate(TARGET)
        self.assertEqual(self.transport.calls, [])

    def test_mismatched_domain_and_target_are_rejected(self):
        api = aws.JournalApiClient(region='us-east-1', account_id='123456789012', api_id='abcdefghij',
                    stage='fixture', domain='d' * 64, repository_id=101,
                    signer=guarded.FixtureSigner(), transport=self.transport)
        with self.assertRaises(guarded.GuardedDispatchError):
            guarded.GuardedDispatcher(api, self.lock, self.repo, **self.options)
        wrong = checkpoint.Target('preflight', 101, 'preflight', 'submit')
        with self.assertRaises(guarded.GuardedDispatchError):
            self.dispatcher.simulate(wrong)
        self.assertEqual(self.transport.calls, [])


if __name__ == '__main__':
    unittest.main()
