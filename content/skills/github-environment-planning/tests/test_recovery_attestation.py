import base64
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ASSETS = Path(__file__).resolve().parents[1] / 'assets/release-protection'
sys.path.insert(0, str(ASSETS))
import experimental_blob_authority as blob
import experimental_checkpoint as checkpoint
import recovery_attestation as recovery


def _integer(value):
    raw = value.to_bytes((value.bit_length() + 7) // 8, 'big')
    return base64.urlsafe_b64encode(raw).rstrip(b'=').decode('ascii')


class RecoveryAssertionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.keys = []
        for name in ('recovery', 'release'):
            private = str(Path(cls.tmp.name) / (name + '.pem'))
            public = str(Path(cls.tmp.name) / (name + '.pub'))
            subprocess.run(['/usr/bin/openssl', 'genpkey', '-algorithm', 'RSA', '-pkeyopt', 'rsa_keygen_bits:2048',
                            '-out', private], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run(['/usr/bin/openssl', 'pkey', '-in', private, '-pubout', '-out', public], check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            out = subprocess.run(['/usr/bin/openssl', 'rsa', '-pubin', '-in', public, '-modulus', '-noout'],
                                 check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True).stdout
            cls.keys.append((private, {'kty': 'RSA', 'n': _integer(int(out.strip().split('=', 1)[1], 16)),
                                       'e': 'AQAB'}))

    def setUp(self):
        self.now = 1000
        self.domain, self.epoch, self.snapshot = 'a' * 64, 'b' * 64, 'c' * 64
        self.trust = recovery.RecoveryTrust(self.domain, 101, self.epoch)
        self.parser = recovery.RecoveryAttestationParser(self.trust, self.keys[0][1],
                                                         forbidden_public_keys=(self.keys[1][1],),
                                                         clock=lambda: self.now)
        target = checkpoint.Target('callback', 101, 'release', 'approve', run_id=3, attempt=1,
                                   deployment_id=4, protected_job_id=5)
        self.intent = checkpoint.Record(self.domain, 7, 'intent', 'd' * 64, 'e' * 32, target)
        self.statement = {'version': 1, 'domain': self.domain, 'repository_id': 101, 'key_epoch': self.epoch,
                          'generation': 7, 'operation': 'e' * 32,
                          'intent_digest': hashlib.sha256(blob._encode(self.intent)).hexdigest(),
                          'snapshot_digest': self.snapshot, 'outcome': 'applied', 'report_digest': 'f' * 64,
                          'issued_at': 1000, 'expires_at': 1100}

    def envelope(self, statement=None, *, key=0, domain=recovery.SIGNATURE_DOMAIN):
        statement = self.statement if statement is None else statement
        raw = recovery._canonical(statement)
        signature = subprocess.run(['/usr/bin/openssl', 'dgst', '-sha256', '-sign', self.keys[key][0]],
                                   input=domain + raw, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, check=True).stdout
        encoded = base64.urlsafe_b64encode(signature).rstrip(b'=').decode('ascii')
        return recovery._canonical({'statement': statement, 'signature': encoded})

    def validate(self, evidence, *, intent=None, snapshot=None, outcome='applied'):
        return self.parser.validate(intent or self.intent, snapshot or self.snapshot, outcome, evidence)

    def test_signature_and_exact_recovery_context(self):
        result = self.validate(self.envelope())
        self.assertEqual((result.outcome, result.snapshot_digest, result.report_digest),
                         ('applied', self.snapshot, 'f' * 64))
        self.assertFalse(hasattr(self.parser, 'verify'), 'assertions alone must not authorize recovery')

    def test_wrong_binding_or_epoch_fails_even_when_signed(self):
        updates = ({'domain': '0' * 64}, {'repository_id': 102}, {'key_epoch': '0' * 64},
                   {'generation': 8}, {'operation': '0' * 32}, {'intent_digest': '0' * 64},
                   {'snapshot_digest': '0' * 64}, {'outcome': 'not_applied'}, {'report_digest': 'not-a-digest'},
                   {'version': True}, {'issued_at': True}, {'extra': 'unapproved'})
        for update in updates:
            with self.subTest(update=update), self.assertRaises(recovery.RecoveryAttestationError):
                self.validate(self.envelope({**self.statement, **update}))
        changed_target = replace(self.intent.target, protected_job_id=6)
        with self.assertRaises(recovery.RecoveryAttestationError):
            self.validate(self.envelope(), intent=replace(self.intent, target=changed_target))
        with self.assertRaises(recovery.RecoveryAttestationError):
            self.validate(self.envelope(), snapshot='0' * 64)
        with self.assertRaises(recovery.RecoveryAttestationError):
            self.validate(self.envelope(), outcome='not_applied')

    def test_old_intent_and_rotated_epoch_are_rejected(self):
        evidence = self.envelope()
        with self.assertRaises(recovery.RecoveryAttestationError):
            self.validate(evidence, intent=replace(self.intent, generation=9, operation='1' * 32))
        rotated = recovery.RecoveryAttestationParser(replace(self.trust, key_epoch='2' * 64), self.keys[0][1],
                                                     forbidden_public_keys=(self.keys[1][1],),
                                                     clock=lambda: self.now)
        with self.assertRaises(recovery.RecoveryAttestationError):
            rotated.validate(self.intent, self.snapshot, 'applied', evidence)

    def test_key_separation_and_signature_domain(self):
        with self.assertRaises(recovery.RecoveryAttestationError):
            recovery.RecoveryAttestationParser(self.trust, self.keys[0][1],
                                                forbidden_public_keys=(self.keys[0][1],))
        with self.assertRaises(recovery.RecoveryAttestationError):
            recovery.RecoveryAttestationParser(self.trust, self.keys[0][1], forbidden_public_keys=())
        for evidence in (self.envelope(key=1), self.envelope(domain=b'')):
            with self.assertRaises(recovery.RecoveryAttestationError):
                self.validate(evidence)

    def test_expiry_and_clock_change_during_signature(self):
        evidence = self.envelope()
        self.now = 1100
        with self.assertRaises(recovery.RecoveryAttestationError):
            self.validate(evidence)
        self.now = 1000
        times = iter((1000, 1100))
        self.parser._clock = lambda: next(times)
        with self.assertRaises(recovery.RecoveryAttestationError):
            self.validate(evidence)
        for update in ({'issued_at': 1001}, {'expires_at': 1301}, {'expires_at': 1000}):
            self.parser._clock = lambda: self.now
            with self.assertRaises(recovery.RecoveryAttestationError):
                self.validate(self.envelope({**self.statement, **update}))

    def test_duplicate_noncanonical_and_malformed_inputs_are_denied(self):
        evidence = self.envelope()
        invalid = (b'{"signature":"x","signature":"x","statement":{}}',
                   json.dumps(json.loads(evidence), indent=2).encode(), evidence + b' ', b'{}', b'x' * 32769)
        for raw in invalid:
            with self.subTest(size=len(raw)), self.assertRaises(recovery.RecoveryAttestationError):
                self.validate(raw)

    def test_signature_alone_is_replayable_and_not_a_recovery_fence(self):
        # Counterexample: the parser is stateless and cannot detect rollback
        # of the journal or establish settlement. Do not use it as a verifier.
        evidence = self.envelope()
        self.assertEqual(self.validate(evidence), self.validate(evidence))

    def test_clock_rollback_can_revive_previously_expired_assertion(self):
        # Counterexample: a stateless parser cannot prove trustworthy time.
        evidence = self.envelope()
        self.now = 1100
        with self.assertRaises(recovery.RecoveryAttestationError):
            self.validate(evidence)
        self.now = 1000
        self.assertEqual(self.validate(evidence).outcome, 'applied')


if __name__ == '__main__':
    unittest.main()
