"""Local contract tests; this SQLite double is not an independent authority."""
import contextlib
import sqlite3
import threading
import unittest
from pathlib import Path

import test_app_host
from test_release_protection import FakeAdmission


class FixtureAuthority:
    """Test-only durable reservation, deliberately lacking recovery/admin isolation."""
    def __init__(self, path, *, suppress=False):
        self.path, self.suppress, self.lost = path, suppress, False
        with contextlib.closing(sqlite3.connect(path)) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS intents (repository INTEGER PRIMARY KEY, target TEXT NOT NULL)')

    def __call__(self, target):
        owner = self
        class Lease:
            def __enter__(self):
                # One authority key per repository, independent of the other
                # target fields. Retain the row across normal and error exits.
                with contextlib.closing(sqlite3.connect(owner.path)) as db, db:
                    db.execute('INSERT INTO intents VALUES (?, ?)', (target[0], repr(target)))
                return self

            def confirm(self, observed):
                with contextlib.closing(sqlite3.connect(owner.path)) as db:
                    row = db.execute('SELECT target FROM intents WHERE repository=?', (target[0],)).fetchone()
                return not owner.lost and observed == target and row == (repr(target),)

            def __exit__(self, typ, value, traceback):
                return owner.suppress
        return Lease()

    def blocked(self, repository=101):
        try:
            with contextlib.closing(sqlite3.connect(self.path)) as db, db:
                db.execute('INSERT INTO intents VALUES (?, ?)', (repository, 'competing writer'))
        except sqlite3.IntegrityError:
            return True
        return False


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.f = test_app_host.AppHostTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.db = str(Path(self.f.temp.name) / 'authority.sqlite')
        self.authority = FixtureAuthority(self.db)

    def host(self, *, verifier=lambda *_: True):
        host = self.f.host(verifier, lambda snapshot, _: contextlib.nullcontext(FakeAdmission(snapshot)))
        host.token_authority = self.authority
        return host

    def test_reservation_covers_mint_callback_revoke_and_survives_success(self):
        host, events = self.host(), []
        def mint():
            self.assertTrue(self.authority.blocked())
            events.append('mint')
            return self.f.github
        original_post = self.f.github.post
        def post(*args):
            self.assertTrue(self.authority.blocked())
            events.append('post')
            return original_post(*args)
        def revoke():
            self.assertTrue(self.authority.blocked())
            events.append('revoke')
        host.client_factory, self.f.github.post, self.f.github.revoke_installation_token = mint, post, revoke
        self.f.send(host)
        self.assertTrue(host.process_one())
        self.assertEqual(events, ['mint', 'post', 'revoke'])
        self.assertEqual(self.f.state(), [('awaiting_reconciliation',)])
        # Reopening is not reconciliation; a competing installation/delivery
        # cannot acquire the same repository after nominal revocation.
        reopened = FixtureAuthority(self.db)
        with self.assertRaises(sqlite3.IntegrityError):
            with reopened((101, 999, 23, 44, 'different', 'hash')):
                self.fail('barrier was cleared')

    def test_missing_or_failed_authority_does_not_issue(self):
        for value in (None, lambda _: (_ for _ in ()).throw(RuntimeError('unavailable'))):
            with self.subTest(value=value):
                f = test_app_host.AppHostTests()
                f.setUp()
                try:
                    host = f.host(lambda *_: True, lambda s, _: contextlib.nullcontext(FakeAdmission(s)))
                    host.token_authority = value
                    calls = []
                    host.client_factory = lambda: calls.append('mint')
                    f.send(host)
                    self.assertTrue(host.process_one())
                    self.assertEqual(calls, [])
                    self.assertEqual(f.state(), [('needs_reconciliation',)])
                finally:
                    f.doCleanups()

    def test_ambiguous_authority_acquisition_reserves_before_lost_response(self):
        original = self.authority
        def unavailable(target):
            lease = original(target)
            class LostAfterReserve:
                def __enter__(self):
                    lease.__enter__()
                    raise OSError('reservation reply lost')
                def __exit__(self, *args):
                    return False
            return LostAfterReserve()
        host = self.host()
        host.token_authority = unavailable
        issued = []
        host.client_factory = lambda: issued.append('mint')
        self.f.send(host)
        self.assertTrue(host.process_one())
        self.assertEqual(issued, [])
        self.assertEqual(self.f.state(), [('needs_reconciliation',)])
        self.assertTrue(FixtureAuthority(self.db).blocked())

    def test_authority_loss_immediately_after_mint_revokes_without_callback(self):
        host = self.host()
        def mint():
            self.authority.lost = True
            return self.f.github
        host.client_factory = mint
        self.f.send(host)
        self.assertTrue(host.process_one())
        self.assertEqual(self.f.github.posts, [])
        self.assertEqual(self.f.github.revocations, 1)
        self.assertEqual(self.f.state(), [('needs_reconciliation',)])
        self.assertTrue(self.authority.blocked())

    def test_loss_after_revocation_requires_reconciliation(self):
        host = self.host()
        def revoke():
            self.authority.lost = True
            self.f.github.revocations += 1
        self.f.github.revoke_installation_token = revoke
        self.f.send(host)
        self.assertTrue(host.process_one())
        self.assertEqual(len(self.f.github.posts), 1)
        self.assertEqual(self.f.github.revocations, 1)
        self.assertEqual(self.f.state(), [('needs_reconciliation',)])
        self.assertTrue(self.authority.blocked())

    def test_authority_dropping_barrier_at_exit_cannot_report_success(self):
        original = self.authority
        def defective(target):
            lease = original(target)
            class ClearsOnExit:
                def __enter__(self):
                    lease.__enter__()
                    return self
                def confirm(self, observed):
                    return lease.confirm(observed)
                def __exit__(self, *args):
                    with contextlib.closing(sqlite3.connect(original.path)) as db, db:
                        db.execute('DELETE FROM intents WHERE repository=?', (target[0],))
                    return False
            return ClearsOnExit()
        host = self.host()
        host.token_authority = defective
        self.f.send(host)
        self.assertTrue(host.process_one())
        self.assertEqual(len(self.f.github.posts), 1)
        self.assertEqual(self.f.github.revocations, 1)
        self.assertEqual(self.f.state(), [('needs_reconciliation',)])
        # Detecting this defect cannot restore a reservation that an
        # untrustworthy authority already dropped.

    def test_post_exit_confirmation_must_return_literal_true(self):
        for answer in (False, None, 1, RuntimeError('confirmation unavailable')):
            with self.subTest(answer=answer):
                f = test_app_host.AppHostTests()
                f.setUp()
                try:
                    authority = FixtureAuthority(str(Path(f.temp.name) / 'authority.sqlite'))
                    def wrapper(target):
                        lease = authority(target)
                        class PostExit:
                            exited = False
                            def __enter__(self):
                                lease.__enter__()
                                return self
                            def confirm(self, observed):
                                if not self.exited:
                                    return lease.confirm(observed)
                                if isinstance(answer, Exception):
                                    raise answer
                                return answer
                            def __exit__(self, *args):
                                self.exited = True
                                return False
                        return PostExit()
                    host = f.host(lambda *_: True,
                                  lambda s, _: contextlib.nullcontext(FakeAdmission(s)))
                    host.token_authority = wrapper
                    f.send(host)
                    self.assertTrue(host.process_one())
                    self.assertEqual(len(f.github.posts), 1)
                    self.assertEqual(f.github.revocations, 1)
                    self.assertEqual(f.state(), [('needs_reconciliation',)])
                    self.assertTrue(authority.blocked())
                finally:
                    f.doCleanups()

    def test_lost_mint_or_revoke_and_suppression_remain_quarantined(self):
        for failure in ('mint', 'policy', 'callback', 'revoke'):
            with self.subTest(failure=failure):
                f = test_app_host.AppHostTests()
                f.setUp()
                try:
                    authority = FixtureAuthority(str(Path(f.temp.name) / 'authority.sqlite'), suppress=True)
                    host = f.host(lambda *_: True, lambda s, _: contextlib.nullcontext(FakeAdmission(s)))
                    host.token_authority = authority
                    if failure == 'mint':
                        def lost():
                            raise OSError('mint may have succeeded')
                        host.client_factory = lost
                    elif failure == 'policy':
                        host.operation_verifier = lambda *_: False
                    elif failure == 'callback':
                        def lost(*_):
                            raise OSError('callback may have succeeded')
                        f.github.post = lost
                    else:
                        def lost():
                            raise OSError('revocation may have succeeded')
                        f.github.revoke_installation_token = lost
                    f.send(host)
                    self.assertTrue(host.process_one())
                    self.assertEqual(f.state(), [('needs_reconciliation',)])
                    self.assertTrue(authority.blocked())
                    self.assertEqual(len(f.github.posts), 1 if failure == 'revoke' else 0)
                    if failure in ('policy', 'callback'):
                        self.assertEqual(f.github.revocations, 1)
                finally:
                    f.doCleanups()

    def test_lost_authority_during_verification_denies_callback_and_revokes(self):
        def verify(*_):
            self.authority.lost = True
            return True
        host = self.host(verifier=verify)
        self.f.send(host)
        self.assertTrue(host.process_one())
        self.assertEqual(self.f.github.posts, [])
        self.assertEqual(self.f.github.revocations, 1)
        self.assertEqual(self.f.state(), [('needs_reconciliation',)])
        self.assertTrue(self.authority.blocked())

    def test_concurrent_second_host_cannot_issue_while_first_mint_is_in_flight(self):
        entered, release = threading.Event(), threading.Event()
        host = self.host()
        def held_mint():
            entered.set()
            if not release.wait(5):
                raise RuntimeError('fixture timeout')
            return self.f.github
        host.client_factory = held_mint
        self.f.send(host)
        thread = threading.Thread(target=host.process_one)
        thread.start()
        self.addCleanup(lambda: (release.set(), thread.join(5)))
        self.assertTrue(entered.wait(5))
        f2 = test_app_host.AppHostTests()
        f2.setUp()
        self.addCleanup(f2.doCleanups)
        second = f2.host(lambda *_: True, lambda s, _: contextlib.nullcontext(FakeAdmission(s)))
        second.token_authority = FixtureAuthority(self.db)
        issued = []
        second.client_factory = lambda: issued.append('mint')
        f2.send(second, HTTP_X_GITHUB_DELIVERY='ffffffff-ffff-ffff-ffff-ffffffffffff')
        self.assertTrue(second.process_one())
        self.assertEqual(issued, [])
        self.assertEqual(f2.state(), [('needs_reconciliation',)])
        release.set()
        thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertTrue(self.authority.blocked())

    def test_interrupted_mint_leaves_intent_across_authority_recreation(self):
        host = self.host()
        def interrupted():
            raise KeyboardInterrupt('synthetic process interruption')
        host.client_factory = interrupted
        self.f.send(host)
        with self.assertRaises(KeyboardInterrupt):
            host.process_one()
        self.assertTrue(FixtureAuthority(self.db).blocked())
        self.assertEqual(self.f.state(), [('processing',)])


if __name__ == '__main__':
    unittest.main()
