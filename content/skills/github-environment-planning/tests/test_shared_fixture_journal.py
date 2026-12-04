from dataclasses import replace
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release-protection'))
import experimental_dynamodb_journal as dynamo
import experimental_repository_reservation as reservations
import fixture_effect_broker as broker
import inbox_transitions as inbox
import shared_fixture_journal as shared
from test_experimental_dynamodb_journal import FakeClient, ARN, TABLE_ID
from test_fixture_effect_journal import ORIGIN, ROLE, INCARNATION, OPERATION, REPOSITORY, APPS, POLICY, WRITER


class SharedJournalTests(unittest.TestCase):
    def setUp(self):
        self.client = FakeClient()
        self.store = dynamo.DynamoJournal(self.client, table_arn=ARN, table_id=TABLE_ID,
            region='us-east-1', incarnation=INCARNATION, domain=reservations.domain_for_origin(ORIGIN),
            repository_id=REPOSITORY.repository_id)
        self.client.partition = self.store._partition
        self.client.entries = [reservations.genesis_entry(ORIGIN, REPOSITORY.repository_id, INCARNATION)]
        self.principal = reservations.Principal(ROLE)
        self.journal = self.make()
        self.key = inbox.RunKey(12, 1)
        self.webhook = inbox.Webhook('12345678-1234-1234-1234-123456789abc', 'a' * 64, 13)
        self.identity = inbox.Identity(5, '.github/workflows/test.yml', 'abc', 'refs/heads/main', 'push', 10, 11, 100, 'b' * 64)
        self.binding = inbox.Binding(14, 15, 13)

    def make(self):
        return shared.SharedFixtureJournal(self.store, repository=REPOSITORY, apps=APPS, origin=ORIGIN,
            allowed_origins=frozenset({ORIGIN}), repository_id=REPOSITORY.repository_id,
            incarnation=INCARNATION, readers=frozenset({ROLE}), reservers=frozenset({ROLE}))

    def append(self, event):
        revision = self.journal._shared_state()[0]
        return self.journal.append_inbox(self.principal, event, revision)

    def release(self):
        self.append(inbox.Event('webhook', self.key, 1, webhook=self.webhook))
        revision = self.journal._shared_state()[0]
        return self.journal.reserve_release(self.principal, reservations.ReserveRequest(OPERATION, revision),
                                            inbox.Event('reserve', self.key, 2))

    def effect(self, reservation, app, kind, target=None, mint=None):
        req = broker._mint_request(101, app) if kind == 'token_mint' else broker._write_request(REPOSITORY, app, target)[1]
        return broker.Effect(reservation, '1' * 32 if kind == 'token_mint' else '2' * 32, kind,
            broker._request_digest(reservation, kind, app, req, mint, target), app, mint, target)

    def test_release_reservation_and_restart_compete_with_writer(self):
        scope = self.release()
        revision, _, reservation, slot, projection, _, _ = self.make()._shared_state()
        self.assertEqual((slot, projection.active, reservation['expected_revision'], projection.epoch),
                         ('release', self.key, scope.generation, scope.generation))
        with self.assertRaises(reservations.ReservationError):
            self.make().reserve_writer(self.principal, reservations.ReserveRequest('different_12345678', revision))
        with self.assertRaises(reservations.ReservationError):
            self.append(inbox.Event('park', self.key, 3, reader_settled=True, expected_epoch=1))
        with self.assertRaises(broker.EffectError):
            self.make().prepare(self.effect(scope, WRITER, 'token_mint'))

    def test_writer_blocks_release_and_release_effects(self):
        scope = self.journal.reserve_writer(self.principal, reservations.ReserveRequest(OPERATION, 1))
        with self.assertRaises(reservations.ReservationError):
            self.make().reserve_release(self.principal, reservations.ReserveRequest('different_12345678', 2),
                                        inbox.Event('reserve', self.key, 1))
        with self.assertRaises(broker.EffectError):
            self.make().prepare(self.effect(scope, POLICY, 'token_mint'))

    def bound_callback(self):
        scope = self.release()
        self.append(inbox.Event('preflight', self.key, 3, identity=self.identity, expected_epoch=scope.generation, expected_authorization_epoch=0))
        self.append(inbox.Event('bind', self.key, 4, binding=self.binding, expected_epoch=scope.generation, expected_authorization_epoch=0))
        mint = self.effect(scope, POLICY, 'token_mint')
        self.journal.prepare(mint)
        self.journal.start(mint)
        self.journal.observe(mint, 201)
        target = broker.checkpoint.Target('callback', 101, 'release', 'reject', 12, 1, 13, 14)
        return scope, mint, target

    def test_callback_requires_exact_durable_binding(self):
        scope, mint, target = self.bound_callback()
        for field in ('run_id', 'attempt', 'deployment_id', 'protected_job_id'):
            bad = replace(target, **{field: getattr(target, field) + 1})
            with self.assertRaises(broker.EffectError):
                self.make().prepare(self.effect(scope, POLICY, 'callback_reject', bad, mint.effect_id))
        good = self.effect(scope, POLICY, 'callback_reject', target, mint.effect_id)
        self.assertTrue(self.make().prepare(good))
        self.journal.start(good)
        self.append(inbox.Event('observe', self.key, 101))
        self.assertTrue(self.make().observe(good, 204))
        self.assertEqual(self.make()._effect_state()[-2][good.effect_id][0], 'effect_observed')
        with self.assertRaises(reservations.ReservationError):
            self.make().reserve_writer(self.principal, reservations.ReserveRequest('different_12345678', self.make()._shared_state()[0]))

    def test_expired_prepared_callback_can_only_record_unsent(self):
        scope, mint, target = self.bound_callback()
        effect = self.effect(scope, POLICY, 'callback_reject', target, mint.effect_id)
        self.journal.prepare(effect)
        self.append(inbox.Event('observe', self.key, 101))
        with self.assertRaises(broker.EffectError):
            self.make().start(effect)
        self.assertTrue(self.make().recover_unsent(effect))
        self.assertEqual(self.make()._effect_state()[-2][effect.effect_id][0], 'effect_unsent')
        self.assertIsNotNone(self.make().status(self.principal)['reservation'])

    def test_inactive_intake_and_stale_revision(self):
        event = inbox.Event('webhook', self.key, 1, webhook=self.webhook)
        self.assertEqual(self.append(event), 2)
        self.assertEqual(self.append(event), 2)
        self.assertIsNone(self.make()._shared_state()[4].active)
        with self.assertRaises(reservations.ReservationError):
            self.journal.append_inbox(self.principal, inbox.Event('observe', self.key, 2), 1)

    def test_reader_cannot_append(self):
        reader = 'AROAABCDEFGHIJKLMNOQ'
        journal = shared.SharedFixtureJournal(self.store, repository=REPOSITORY, apps=APPS, origin=ORIGIN,
            allowed_origins=frozenset({ORIGIN}), repository_id=REPOSITORY.repository_id,
            incarnation=INCARNATION, readers=frozenset({ROLE, reader}), reservers=frozenset({ROLE}))
        for event in (inbox.Event('observe', self.key, 1), inbox.Event('webhook', self.key, 1, webhook=self.webhook)):
            with self.assertRaises(reservations.ReservationError):
                journal.append_inbox(reservations.Principal(reader), event, 1)
        self.assertEqual(len(self.client.entries), 1)

    def test_fixture_configuration_is_pinned_by_inactive_webhook(self):
        self.append(inbox.Event('webhook', self.key, 1, webhook=self.webhook))
        changed = shared.SharedFixtureJournal(self.store, repository=replace(REPOSITORY, environment='staging'),
            apps=APPS, origin=ORIGIN, allowed_origins=frozenset({ORIGIN}),
            repository_id=REPOSITORY.repository_id, incarnation=INCARNATION,
            readers=frozenset({ROLE}), reservers=frozenset({ROLE}))
        with self.assertRaises(reservations.ReservationError):
            changed.status(self.principal)
        with self.assertRaises(reservations.ReservationError):
            changed.append_inbox(self.principal, inbox.Event('observe', self.key, 2), 2)

    def test_active_writer_reservation_pins_apps_and_repository(self):
        self.journal.reserve_writer(self.principal, reservations.ReserveRequest(OPERATION, 1))
        changed_apps = tuple(replace(app, installation_id=app.installation_id + 100)
                             if app.role == 'writer' else app for app in APPS)
        for repo, apps in ((REPOSITORY, changed_apps), (replace(REPOSITORY, variable='OTHER'), APPS)):
            changed = shared.SharedFixtureJournal(self.store, repository=repo, apps=apps, origin=ORIGIN,
                allowed_origins=frozenset({ORIGIN}), repository_id=REPOSITORY.repository_id,
                incarnation=INCARNATION, readers=frozenset({ROLE}), reservers=frozenset({ROLE}))
            with self.assertRaises(reservations.ReservationError):
                changed.status(self.principal)

    def test_missing_configuration_pin_is_rejected(self):
        revision, events = self.journal._read_events()
        kind, payload = inbox.encode_event(inbox.Event('webhook', self.key, 1, webhook=self.webhook))
        self.journal._append_event(revision, events, 'inbox_' + kind, payload)
        with self.assertRaises(reservations.ReservationError):
            self.make().status(self.principal)


if __name__ == '__main__':
    unittest.main()
