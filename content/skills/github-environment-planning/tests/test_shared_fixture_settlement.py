from pathlib import Path
import hashlib
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release-protection'))
import experimental_repository_reservation as reservations
import fixture_effect_broker as broker
import inbox_transitions as inbox
import shared_fixture_journal as shared
from test_shared_fixture_journal import SharedJournalTests
from test_fixture_effect_journal import ORIGIN, ROLE, INCARNATION, OPERATION, REPOSITORY, APPS, WRITER, POLICY

RECOVERY = 'AROAABCDEFGHIJKLMNOQ'
GRAPH = next(app for app in APPS if app.role == 'graph_reader')


class SettlementTests(SharedJournalTests):
    def make_verified(self, verifier=lambda evidence: b'independent mock report'):
        return shared.SharedFixtureJournal(self.store, repository=REPOSITORY, apps=APPS, origin=ORIGIN,
            allowed_origins=frozenset({ORIGIN}), repository_id=REPOSITORY.repository_id,
            incarnation=INCARNATION, readers=frozenset({ROLE, RECOVERY}), reservers=frozenset({ROLE}),
            recovery_roles=frozenset({RECOVERY}), settlement_verifier=verifier)

    def head(self, journal):
        revision, events = journal._read_events()
        raw = journal._genesis if not events else reservations._json(events[-1]).encode('ascii')
        return revision, hashlib.sha256(raw).hexdigest()

    def fixture(self, revoke=True):
        self.journal = self.make_verified()
        scope = self.release()
        self.append(inbox.Event('preflight', self.key, 3, identity=self.identity,
                                expected_epoch=scope.generation, expected_authorization_epoch=0))
        mint = self.effect(scope, GRAPH, 'token_mint')
        self.journal.prepare(mint)
        self.journal.start(mint)
        self.journal.observe(mint, 201)
        if revoke:
            req = broker._REVOKE
            rev = broker.Effect(scope, '3' * 32, 'token_revoke',
                broker._request_digest(scope, 'token_revoke', GRAPH, req, mint.effect_id, None), GRAPH, mint.effect_id)
            self.journal.prepare(rev)
            self.journal.start(rev)
            self.journal.observe(rev, 204)
        return scope

    def settle(self, journal, scope, **overrides):
        revision, head = self.head(journal)
        args = dict(expected_revision=revision, expected_head=head, operation_id=scope.operation_id,
                    generation=scope.generation, kind='park',
                    event=inbox.Event('park', self.key, 4, reader_settled=True, expected_epoch=scope.generation))
        args.update(overrides)
        return journal.settle(reservations.Principal(RECOVERY), **args)

    def test_verified_park_resume_and_replay(self):
        scope = self.fixture()
        self.assertTrue(self.settle(self.journal, scope))
        restarted = self.make_verified()
        revision, events, reservation, _, projection, _, _ = restarted._shared_state()
        self.assertIsNone(reservation)
        self.assertIsNone(projection.active)
        self.assertEqual(events[-1]['payload']['report_digest'], hashlib.sha256(b'independent mock report').hexdigest())
        with self.assertRaises(reservations.ReservationError):
            restarted.reserve_release(self.principal, reservations.ReserveRequest(OPERATION, revision),
                                      inbox.Event('reserve', self.key, 5))
        resumed = restarted.reserve_release(self.principal, reservations.ReserveRequest('resume_1234567890', revision),
                                            inbox.Event('reserve', self.key, 5))
        self.assertEqual(restarted._shared_state()[4].epoch, resumed.generation)

    def test_park_rejects_expiry_at_settlement_time(self):
        scope = self.fixture()
        with self.assertRaises(reservations.ReservationError):
            self.settle(self.journal, scope,
                        event=inbox.Event('park', self.key, self.identity.expires,
                                          reader_settled=True, expected_epoch=scope.generation))
        self.assertIsNotNone(self.make_verified()._shared_state()[2])

    def test_denials_and_unrevoked_mint(self):
        scope = self.fixture(revoke=False)
        with self.assertRaises(reservations.ReservationError):
            self.settle(self.journal, scope)
        self.assertIsNotNone(self.make_verified()._shared_state()[2])
        with self.assertRaises(reservations.ReservationError):
            self.settle(self.make_verified(verifier=None), scope)
        with self.assertRaises(reservations.ReservationError):
            self.settle(self.journal, scope, expected_head='0' * 64)
        revision, head = self.head(self.journal)
        with self.assertRaises(reservations.ReservationError):
            self.journal.settle(self.principal, expected_revision=revision, expected_head=head,
                operation_id=scope.operation_id, generation=scope.generation, kind='park',
                event=inbox.Event('park', self.key, 4, reader_settled=True, expected_epoch=scope.generation))

    def test_unknown_started_effect_cannot_settle(self):
        scope = self.fixture(revoke=False)
        req = broker._REVOKE
        rev = broker.Effect(scope, '3' * 32, 'token_revoke',
            broker._request_digest(scope, 'token_revoke', GRAPH, req, '1' * 32, None), GRAPH, '1' * 32)
        self.journal.prepare(rev)
        self.journal.start(rev)
        with self.assertRaises(reservations.ReservationError):
            self.settle(self.journal, scope)
        self.assertEqual(self.make_verified()._shared_state()[-1], rev.effect_id)

    def complete_write(self, scope, app, target, kind):
        mint = self.effect(scope, app, 'token_mint')
        self.journal.prepare(mint)
        self.journal.start(mint)
        self.journal.observe(mint, 201)
        write = self.effect(scope, app, kind, target, mint.effect_id)
        self.journal.prepare(write)
        self.journal.start(write)
        self.journal.observe(write, 204)
        rev = broker.Effect(scope, '3' * 32, 'token_revoke',
            broker._request_digest(scope, 'token_revoke', app, broker._REVOKE, mint.effect_id, None), app, mint.effect_id)
        self.journal.prepare(rev)
        self.journal.start(rev)
        self.journal.observe(rev, 204)

    def test_verified_writer_settlement_advances_authorization_epoch(self):
        self.journal = self.make_verified()
        scope = self.journal.reserve_writer(self.principal, reservations.ReserveRequest(OPERATION, 1))
        target = broker.checkpoint.Target('repository_variable', 101, 'OPT_IN', 'set_true', before='false')
        self.complete_write(scope, WRITER, target, 'variable_patch')
        self.settle(self.journal, scope, kind='writer', event=inbox.Event('writer_update', self.key, 4,
                                                                         expected_authorization_epoch=0))
        self.assertEqual(self.make_verified()._shared_state()[4].authorization_epoch, 1)

    def test_verified_callback_resolution_tombstones_run(self):
        self.journal = self.make_verified()
        scope = self.release()
        self.append(inbox.Event('preflight', self.key, 3, identity=self.identity,
                                expected_epoch=scope.generation, expected_authorization_epoch=0))
        self.append(inbox.Event('bind', self.key, 4, binding=self.binding,
                                expected_epoch=scope.generation, expected_authorization_epoch=0))
        target = broker.checkpoint.Target('callback', 101, 'release', 'reject', 12, 1, 13, 14)
        self.complete_write(scope, POLICY, target, 'callback_reject')
        self.settle(self.journal, scope, kind='resolve',
                    event=inbox.Event('resolve', self.key, 5, expected_epoch=scope.generation))
        projection = self.make_verified()._shared_state()[4]
        self.assertTrue(projection.runs[0].tombstone)


if __name__ == '__main__':
    unittest.main()
