import base64
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock


ASSETS = Path(__file__).resolve().parents[1] / 'assets/release-protection'
sys.path.insert(0, str(ASSETS))
import owner_attestation as audit


def encode_int(value):
    data = value.to_bytes((value.bit_length() + 7) // 8, 'big')
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')


class OwnerAttestationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.keys = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.keys.cleanup)
        cls.private_key = str(Path(cls.keys.name) / 'test-only.pem')
        cls.public_key = str(Path(cls.keys.name) / 'test-only-public.pem')
        subprocess.run(['/usr/bin/openssl', 'genpkey', '-algorithm', 'RSA', '-pkeyopt', 'rsa_keygen_bits:2048',
                        '-out', cls.private_key], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(['/usr/bin/openssl', 'pkey', '-in', cls.private_key, '-pubout', '-out', cls.public_key],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        result = subprocess.run(['/usr/bin/openssl', 'rsa', '-pubin', '-in', cls.public_key, '-modulus', '-noout'],
                                check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        cls.jwk = {'kty': 'RSA', 'n': encode_int(int(result.stdout.strip().split('=', 1)[1], 16)), 'e': 'AQAB'}

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = str(Path(self.temp.name) / 'challenges.sqlite')
        self.now = 1000
        self.clock = lambda: self.now
        self.store = audit.ChallengeStore(self.path, clock=self.clock)
        self.config = audit.AttestationConfig(owner_id=10, repository_id=101, controller_app_id=22,
                                              controller_installation_id=23)
        self.verifier = audit.OwnerAttestationVerifier(self.config, self.jwk, self.store, clock=self.clock)
        self.challenge = self.store.issue()
        self.statement = {'version': 1, 'owner_id': 10, 'repository_id': 101, 'controller_app_id': 22,
                          'controller_installation_id': 23, 'challenge': self.challenge,
                          'issued_at': 1000, 'expires_at': 1100, 'controller_routing': True,
                          'inventory': {name: {'status': 'unknown'} for name in audit.CATEGORIES}}
        self.statement['inventory']['installed_apps'] = {'status': 'reviewed', 'ids': [22, 24]}
        self.statement['inventory']['deploy_keys'] = {'status': 'reviewed', 'ids': []}

    @staticmethod
    def canonical(value):
        return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()

    def signature(self, raw):
        return subprocess.run(['/usr/bin/openssl', 'dgst', '-sha256', '-sign', self.private_key],
                              input=audit.SIGNATURE_DOMAIN + raw,
                              check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout

    def test_signed_assertion_is_one_time_across_restart(self):
        raw = self.canonical(self.statement)
        signature = self.signature(raw)
        self.assertEqual(self.verifier.verify(raw, signature, self.challenge), self.statement)
        restarted = audit.OwnerAttestationVerifier(self.config, self.jwk,
                                                   audit.ChallengeStore(self.path, clock=self.clock),
                                                   clock=self.clock)
        self.assertIsNone(restarted.verify(raw, signature, self.challenge))
        self.assertNotIn(raw, Path(self.path).read_bytes())
        self.assertNotIn(signature, Path(self.path).read_bytes())

    def test_restoring_old_challenge_database_permits_signed_assertion_replay(self):
        # Counterexample: a previously valid SQLite snapshot loses consumption
        # history. This demonstrates the missing anti-rollback control; it is
        # not evidence that the challenge ledger is qualified for activation.
        snapshot = str(Path(self.temp.name) / 'old-challenges.sqlite')
        with sqlite3.connect(self.path) as source, sqlite3.connect(snapshot) as copy:
            source.backup(copy)
        raw = self.canonical(self.statement)
        signature = self.signature(raw)
        self.assertEqual(self.verifier.verify(raw, signature, self.challenge), self.statement)
        self.assertIsNone(self.verifier.verify(raw, signature, self.challenge))
        with sqlite3.connect(snapshot) as source, sqlite3.connect(self.path) as restored:
            source.backup(restored)
        restarted = audit.OwnerAttestationVerifier(self.config, self.jwk,
                                                   audit.ChallengeStore(self.path, clock=self.clock),
                                                   clock=self.clock)
        self.assertEqual(restarted.verify(raw, signature, self.challenge), self.statement)

    def test_wrong_binding_inventory_time_and_noncanonical_fail_without_consuming(self):
        changes = [
            {'repository_id': 102}, {'owner_id': 11}, {'controller_app_id': 99},
            {'controller_installation_id': 99}, {'challenge': 'a' * 64},
            {'controller_routing': False}, {'issued_at': 1001}, {'expires_at': 1000},
            {'issued_at': 999},
            {'expires_at': 1301}, {'version': True}, {'unexpected': 'secret'},
        ]
        for update in changes:
            with self.subTest(update=update):
                raw = self.canonical({**self.statement, **update})
                self.assertIsNone(self.verifier.verify(raw, self.signature(raw), self.challenge))
        inventories = [
            {**self.statement['inventory'], 'authorized_apps': {'status': 'unknown', 'ids': []}},
            {**self.statement['inventory'], 'oauth_apps': {'status': 'reviewed'}},
            {**self.statement['inventory'], 'oauth_apps': {'status': 'reviewed', 'ids': [2, 2]}},
            {**self.statement['inventory'], 'oauth_apps': {'status': 'reviewed', 'ids': [2, 1]}},
            {**self.statement['inventory'], 'oauth_apps': {'status': 'reviewed', 'ids': ['ghp_SECRET']}},
            {**self.statement['inventory'], 'installed_apps': {'status': 'reviewed', 'ids': []}},
            {name: {'status': 'unknown'} for name in audit.CATEGORIES if name != 'deploy_keys'},
        ]
        for inventory in inventories:
            with self.subTest(inventory=inventory):
                raw = self.canonical({**self.statement, 'inventory': inventory})
                self.assertIsNone(self.verifier.verify(raw, self.signature(raw), self.challenge))
        noncanonical = json.dumps(self.statement, indent=2).encode()
        self.assertIsNone(self.verifier.verify(noncanonical, self.signature(noncanonical), self.challenge))
        duplicate = b'{"version":1,"version":1}'
        self.assertIsNone(self.verifier.verify(duplicate, self.signature(duplicate), self.challenge))
        raw = self.canonical(self.statement)
        self.assertIsNone(self.verifier.verify(raw, b'x' * 256, self.challenge))
        undomained = subprocess.run(['/usr/bin/openssl', 'dgst', '-sha256', '-sign', self.private_key],
                                    input=raw, check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout
        self.assertIsNone(self.verifier.verify(raw, undomained, self.challenge))
        self.assertIsNone(self.verifier.verify(raw, self.signature(raw), 'b' * 64))
        self.assertEqual(self.verifier.verify(raw, self.signature(raw), self.challenge), self.statement)

    def test_expired_statement_or_challenge_is_denied(self):
        raw = self.canonical(self.statement)
        self.now = 1100
        self.assertIsNone(self.verifier.verify(raw, self.signature(raw), self.challenge))
        fresh = {**self.statement, 'issued_at': 1601, 'expires_at': 1700}
        self.now = 1601
        raw = self.canonical(fresh)
        self.assertIsNone(self.verifier.verify(raw, self.signature(raw), self.challenge))

    def test_expiry_during_challenge_consumption_denies(self):
        raw = self.canonical(self.statement)
        signature = self.signature(raw)
        # The ledger clock is read after acquiring its write transaction.
        self.store.clock = lambda: 1100
        self.assertIsNone(self.verifier.verify(raw, signature, self.challenge))
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute('SELECT used FROM challenges').fetchone(), (0,))

        path = str(Path(self.temp.name) / 'second.sqlite')
        store = audit.ChallengeStore(path, clock=self.clock)
        challenge = store.issue()
        statement = {**self.statement, 'challenge': challenge}
        raw = self.canonical(statement)
        signature = self.signature(raw)
        verifier = audit.OwnerAttestationVerifier(self.config, self.jwk, store, clock=self.clock)
        times = iter((1000, 1000, 1100))
        verifier.clock = lambda: next(times)
        # The final expiry check can deny after consumption; it never reopens
        # the one-time challenge when its result becomes uncertain.
        self.assertIsNone(verifier.verify(raw, signature, challenge))
        with sqlite3.connect(path) as db:
            self.assertEqual(db.execute('SELECT used FROM challenges').fetchone(), (1,))
        verifier.clock = self.clock
        self.assertIsNone(verifier.verify(raw, signature, challenge))

    def test_expired_observation_cannot_be_accepted_after_clock_rollback_or_restart(self):
        raw = self.canonical(self.statement)
        signature = self.signature(raw)
        self.now = 1100
        self.assertIsNone(self.verifier.verify(raw, signature, self.challenge))
        self.now = 1000
        self.assertIsNone(self.verifier.verify(raw, signature, self.challenge))
        restarted = audit.ChallengeStore(self.path, clock=self.clock)
        verifier = audit.OwnerAttestationVerifier(self.config, self.jwk, restarted, clock=self.clock)
        self.assertIsNone(verifier.verify(raw, signature, self.challenge))
        with self.assertRaises(audit.AttestationError):
            restarted.issue()
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute('SELECT used FROM challenges').fetchone(), (0,))
            self.assertEqual(db.execute('SELECT latest FROM clock_watermark').fetchone(), (1100,))

    def test_invalid_request_still_records_forward_clock_before_denial(self):
        self.now = 1050
        self.assertIsNone(self.verifier.verify(b'', b'', 'invalid'))
        self.now = 1000
        raw = self.canonical(self.statement)
        self.assertIsNone(self.verifier.verify(raw, self.signature(raw), self.challenge))

    def test_concurrent_replays_accept_only_once(self):
        raw = self.canonical(self.statement)
        signature = self.signature(raw)
        barrier = threading.Barrier(3)
        results = []
        def verify():
            barrier.wait()
            results.append(self.verifier.verify(raw, signature, self.challenge))
        threads = [threading.Thread(target=verify) for _ in range(2)]
        for thread in threads:
            thread.start()
        barrier.wait()
        for thread in threads:
            thread.join(timeout=10)
            self.assertFalse(thread.is_alive())
        self.assertEqual(sum(result is not None for result in results), 1)
        self.assertEqual(sum(result is None for result in results), 1)

    def test_bad_key_config_and_unsafe_storage_are_rejected(self):
        for key in ({**self.jwk, 'e': 'AQAB', 'd': 'secret'}, {**self.jwk, 'n': 'AA'}, {**self.jwk, 'kty': 'EC'}):
            with self.subTest(key=key), self.assertRaises(audit.AttestationError):
                audit.OwnerAttestationVerifier(self.config, key, self.store, clock=self.clock)
        unsafe = Path(self.temp.name) / 'unsafe'
        unsafe.mkdir(mode=0o700)
        unsafe.chmod(0o755)
        with self.assertRaises(audit.AttestationError):
            audit.ChallengeStore(unsafe / 'db.sqlite', clock=self.clock)
        link = Path(self.temp.name) / 'link.sqlite'
        link.symlink_to(self.path)
        with self.assertRaises(audit.AttestationError):
            audit.ChallengeStore(link, clock=self.clock)

    def test_unexpected_challenge_schema_is_rejected(self):
        path = str(Path(self.temp.name) / 'legacy.sqlite')
        with sqlite3.connect(path) as db:
            db.execute('CREATE TABLE challenges (nonce TEXT, created INTEGER, used INTEGER)')
            db.execute('INSERT INTO challenges VALUES (?, ?, ?)', ('a' * 64, 1000, None))
        Path(path).chmod(0o600)
        with self.assertRaises(audit.AttestationError):
            audit.ChallengeStore(path, clock=self.clock)

    def test_legacy_schema_is_not_migrated_without_a_watermark(self):
        path = str(Path(self.temp.name) / 'prior.sqlite')
        with sqlite3.connect(path) as db:
            db.execute(audit._TABLE)
            db.execute('INSERT INTO challenges VALUES (?, ?, ?)', ('a' * 64, 1000, 0))
        Path(path).chmod(0o600)
        with self.assertRaises(audit.AttestationError):
            audit.ChallengeStore(path, clock=self.clock)
        with sqlite3.connect(path) as db:
            self.assertEqual(db.execute('SELECT used FROM challenges').fetchone(), (0,))

    def test_invalid_clock_watermark_fails_closed(self):
        with sqlite3.connect(self.path) as db:
            db.execute('PRAGMA ignore_check_constraints = ON')
            db.execute('UPDATE clock_watermark SET latest=0')
        with self.assertRaises(audit.AttestationError):
            self.store.issue()
        raw = self.canonical(self.statement)
        self.assertIsNone(self.verifier.verify(raw, self.signature(raw), self.challenge))

    def test_corrupt_challenge_state_fails_closed(self):
        with sqlite3.connect(self.path) as db:
            db.execute('PRAGMA ignore_check_constraints = ON')
            db.execute('UPDATE challenges SET used=2 WHERE nonce=?', (self.challenge,))
        with self.assertRaises(audit.AttestationError):
            self.store.issue()
        raw = self.canonical(self.statement)
        self.assertIsNone(self.verifier.verify(raw, self.signature(raw), self.challenge))

    def test_full_challenge_ledger_denies_new_challenges(self):
        with mock.patch.object(audit, 'MAX_CHALLENGES', 1):
            with self.assertRaises(audit.AttestationError):
                self.store.issue()
        raw = self.canonical(self.statement)
        self.assertEqual(self.verifier.verify(raw, self.signature(raw), self.challenge), self.statement)


if __name__ == '__main__':
    unittest.main()
