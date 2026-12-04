import pathlib
import sys
import unittest
from dataclasses import replace

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'assets' / 'release-protection'))
import inbox_transitions as inbox


class InboxTransitionsTest(unittest.TestCase):
    def setUp(self):
        self.key = inbox.RunKey(10, 1)
        self.other = inbox.RunKey(11, 1)
        self.identity = inbox.Identity(3, '.github/workflows/run.yml', 'abc', 'refs/heads/main', 'push', 7, 8, 100, 'a' * 64)
        self.webhook = inbox.Webhook('12345678-1234-1234-1234-123456789abc', 'b' * 64, 11)
        self.binding = inbox.Binding(9, 10, 11)
        self.state = inbox.State()

    def event(self, kind, key=None, now=10, **kw):
        return inbox.Event(kind, key or self.key, now, **kw)

    def apply(self, kind, **kw):
        if kind in ('preflight', 'bind'):
            kw.setdefault('expected_epoch', self.state.epoch)
            kw.setdefault('expected_authorization_epoch', self.state.authorization_epoch)
        self.state = inbox.apply(self.state, self.event(kind, **kw))

    def test_ingress_order_duplicate_and_binding(self):
        self.apply('reserve')
        self.apply('webhook', webhook=self.webhook)
        self.apply('preflight', identity=self.identity)
        self.apply('preflight', identity=self.identity, now=20)
        self.assertEqual(self.state.runs[0].identity.expires, 100)
        with self.assertRaises(inbox.Denied):
            self.apply('preflight', identity=replace(self.identity, expires=200))
        self.apply('bind', binding=self.binding)
        self.apply('bind', binding=self.binding)
        with self.assertRaises(inbox.Denied):
            self.apply('bind', binding=replace(self.binding, deployment_id=12))

    def test_slot_settlement_epochs_and_tombstone(self):
        self.apply('reserve')
        with self.assertRaises(inbox.Denied):
            self.apply('reserve', key=self.other)
        with self.assertRaises(inbox.Denied):
            self.apply('park')
        self.apply('park', reader_settled=True, expected_epoch=1)
        self.apply('reserve', key=self.other)
        self.apply('resolve', key=self.other, expected_epoch=3)
        with self.assertRaises(inbox.Denied):
            self.apply('reserve', key=self.other)
        self.apply('reserve')
        self.assertEqual(self.state.epoch, 5)

    def test_expiry_and_clock_rollback(self):
        self.apply('reserve')
        self.apply('preflight', identity=self.identity)
        self.apply('reserve', now=101)
        self.assertTrue(self.state.runs[0].expired)
        with self.assertRaises(inbox.Denied):
            self.apply('preflight', now=1, identity=self.identity)
        with self.assertRaises(inbox.Denied):
            self.apply('bind', now=1, binding=self.binding)

    def test_replay_is_deterministic(self):
        events = [self.event('reserve'), self.event('webhook', webhook=self.webhook), self.event('preflight', identity=self.identity, expected_epoch=1, expected_authorization_epoch=0),
                  self.event('park', reader_settled=True, expected_epoch=1), self.event('reserve', now=20),
                  self.event('bind', binding=self.binding, expected_epoch=3, expected_authorization_epoch=0), self.event('resolve', expected_epoch=3)]
        def replay():
            state = inbox.State()
            for event in events:
                state = inbox.apply(state, event)
            return state
        self.assertEqual(replay(), replay())
        self.assertTrue(replay().runs[0].tombstone)

    def test_run_tombstone_covers_attempts(self):
        self.apply('reserve')
        self.apply('resolve', expected_epoch=1)
        with self.assertRaises(inbox.Denied):
            self.apply('reserve', key=inbox.RunKey(self.key.run_id, 2))

    def test_first_attempt_only_and_stale_observation(self):
        retry = inbox.RunKey(self.key.run_id, 2)
        self.apply('reserve', key=retry)
        with self.assertRaises(inbox.Denied):
            self.apply('preflight', key=retry, identity=self.identity)
        self.apply('park', key=retry, reader_settled=True, expected_epoch=1)
        self.apply('reserve', key=retry)
        with self.assertRaises(inbox.Denied):
            self.apply('park', key=retry, reader_settled=True, expected_epoch=1)
        with self.assertRaises(inbox.Denied):
            self.apply('resolve', key=retry, expected_epoch=1)

    def test_event_codec_strict_roundtrip(self):
        events = [self.event('observe'), self.event('reserve'),
                  self.event('preflight', identity=self.identity, expected_epoch=1, expected_authorization_epoch=0), self.event('webhook', webhook=self.webhook), self.event('bind', binding=self.binding, expected_epoch=1, expected_authorization_epoch=0),
                  self.event('park', reader_settled=True, expected_epoch=1),
                  self.event('resolve', expected_epoch=3), self.event('writer_update', expected_authorization_epoch=0)]
        for event in events:
            kind, payload = inbox.encode_event(event)
            self.assertEqual(inbox.decode_event(kind, payload), event)
            with self.assertRaises(inbox.Denied):
                inbox.decode_event(kind, dict(payload, unexpected=True))
        with self.assertRaises(inbox.Denied):
            inbox.decode_event('park', {'run_id': 10, 'attempt': 1, 'now': 10,
                                        'expected_epoch': True, 'reader_settled': True})

    def test_webhook_conflicts_and_signed_deployment(self):
        self.apply('reserve')
        self.apply('preflight', identity=self.identity)
        self.apply('webhook', webhook=self.webhook)
        before = self.state
        self.apply('webhook', webhook=self.webhook)
        self.assertEqual(before, self.state)
        with self.assertRaises(inbox.Denied):
            self.apply('webhook', webhook=replace(self.webhook, payload_digest='c' * 64))
        with self.assertRaises(inbox.Denied):
            self.apply('preflight', identity=replace(self.identity, graph_digest='c' * 64))
        with self.assertRaises(inbox.Denied):
            self.apply('bind', binding=replace(self.binding, deployment_id=12))
        self.apply('bind', binding=self.binding)
        self.apply('park', reader_settled=True, expected_epoch=1)
        self.apply('reserve', key=self.other)
        with self.assertRaises(inbox.Denied):
            self.apply('webhook', key=self.other, webhook=self.webhook)

    def test_writer_update_invalidates_parked_evidence(self):
        self.apply('reserve')
        self.apply('webhook', webhook=self.webhook)
        self.apply('preflight', identity=self.identity)
        self.apply('park', reader_settled=True, expected_epoch=1)
        self.apply('writer_update', expected_authorization_epoch=0)
        with self.assertRaises(inbox.Denied):
            self.apply('writer_update', expected_authorization_epoch=0)
        self.apply('reserve')
        with self.assertRaises(inbox.Denied):
            self.apply('preflight', identity=self.identity)
        with self.assertRaises(inbox.Denied):
            self.apply('bind', binding=self.binding)

    def test_delayed_first_intake_and_binding_reject_stale_generation(self):
        self.apply('reserve')
        delayed = self.event('preflight', identity=self.identity, expected_epoch=1, expected_authorization_epoch=0)
        self.apply('park', reader_settled=True, expected_epoch=1)
        self.apply('writer_update', expected_authorization_epoch=0)
        self.apply('reserve')
        with self.assertRaises(inbox.Denied):
            inbox.apply(self.state, delayed)
        with self.assertRaises(inbox.Denied):
            self.apply('preflight', identity=self.identity, expected_epoch=3, expected_authorization_epoch=0)
        self.apply('preflight', identity=self.identity)
        self.apply('webhook', webhook=self.webhook)
        with self.assertRaises(inbox.Denied):
            self.apply('bind', binding=self.binding, expected_epoch=1, expected_authorization_epoch=1)
        self.apply('bind', binding=self.binding)


if __name__ == '__main__':
    unittest.main()
