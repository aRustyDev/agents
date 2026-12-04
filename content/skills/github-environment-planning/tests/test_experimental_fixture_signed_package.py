"""Real local RSA checks for a synthetic detached ZIP-signature format."""
import base64
from dataclasses import replace
import hashlib
import io
import subprocess
import unittest
import warnings
import zipfile

import test_recovery_attestation as keys
import experimental_fixture_signed_package as package
import recovery_attestation


class FixtureSignedPackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        keys.RecoveryAssertionTests.setUpClass()
        cls.keys = keys.RecoveryAssertionTests.keys

    @classmethod
    def tearDownClass(cls):
        keys.RecoveryAssertionTests.doClassCleanups()

    def setUp(self):
        self.source = b'def handler(event, context): return None\n'
        self.archive = self.make_zip([('handler.py', self.source)])
        self.pins = package.FixturePins(hashlib.sha256(self.source).hexdigest(),
                                        base64.b64encode(hashlib.sha256(self.archive).digest()).decode())
        self.envelope = self.sign(self.archive, self.pins)

    @staticmethod
    def make_zip(entries):
        stream = io.BytesIO()
        with warnings.catch_warnings():
            warnings.filterwarnings('ignore', message="Duplicate name:.*", category=UserWarning)
            with zipfile.ZipFile(stream, 'w') as archive:
                for name, data in entries:
                    archive.writestr(name, data)
        return stream.getvalue()

    def sign(self, archive, pins, *, key_index=0, statement_change=None, sign_domain=package.DOMAIN):
        public, _ = recovery_attestation._jwk(self.keys[key_index][1])
        statement = {'version': 1, 'signer': hashlib.sha256(public).hexdigest(),
                     'source_sha256': pins.source_sha256,
                     'package_sha256': hashlib.sha256(archive).hexdigest()}
        if statement_change:
            statement.update(statement_change)
        result = subprocess.run(['/usr/bin/openssl', 'dgst', '-sha256', '-sign', self.keys[key_index][0]],
                                input=sign_domain + recovery_attestation._canonical(statement),
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True)
        signature = base64.urlsafe_b64encode(result.stdout).rstrip(b'=').decode('ascii')
        return recovery_attestation._canonical({'statement': statement, 'signature': signature})

    def inspect(self, archive=None, pins=None, envelope=None, key_index=0):
        return package.inspect(self.keys[key_index][1], pins or self.pins,
                               archive if archive is not None else self.archive,
                               envelope if envelope is not None else self.envelope)

    def test_real_signature_archive_and_deployment_pin_match(self):
        self.assertRegex(self.inspect(), r'^[0-9a-f]{64}$')
        self.assertFalse(hasattr(package, 'verify'))

    def test_tampered_package_and_deployment_digest_are_rejected(self):
        with self.assertRaises(package.FixturePackageError):
            self.inspect(archive=self.archive + b'changed')
        with self.assertRaises(package.FixturePackageError):
            self.inspect(pins=replace(self.pins, deployed_code_sha256=base64.b64encode(b'x' * 32).decode()))

    def test_signature_key_domain_and_envelope_are_bound(self):
        for envelope in (self.sign(self.archive, self.pins, key_index=1),
                         self.sign(self.archive, self.pins, sign_domain=b''),
                         self.envelope + b' ', b'{"statement":{},"signature":"x","signature":"x"}'):
            with self.subTest(envelope=envelope[:20]), self.assertRaises(package.FixturePackageError):
                self.inspect(envelope=envelope)
        with self.assertRaises(package.FixturePackageError):
            self.inspect(key_index=1)

    def test_extra_or_renamed_members_rejected_even_when_resigned(self):
        for entries in ([('handler.py', self.source), ('evil.py', b'bad')],
                        [('../handler.py', self.source)], [('handler.py', self.source), ('handler.py', self.source)]):
            with self.subTest(count=len(entries)):
                archive = self.make_zip(entries)
                pins = replace(self.pins, deployed_code_sha256=base64.b64encode(hashlib.sha256(archive).digest()).decode())
                with self.assertRaises(package.FixturePackageError):
                    self.inspect(archive=archive, pins=pins, envelope=self.sign(archive, pins))

    def test_attacker_signed_different_source_cannot_match_source_pin(self):
        archive = self.make_zip([('handler.py', b'def handler(event, context): return 42\n')])
        pins = replace(self.pins, deployed_code_sha256=base64.b64encode(hashlib.sha256(archive).digest()).decode())
        with self.assertRaises(package.FixturePackageError):
            self.inspect(archive=archive, pins=pins, envelope=self.sign(archive, pins))

    def test_unauthenticated_pins_can_make_a_different_signed_package_pass(self):
        # This fixture checks consistency only. It cannot establish custody of
        # the signing key or provenance of caller-provided deployment pins.
        source = b'def handler(event, context): return 42\n'
        archive = self.make_zip([('handler.py', source)])
        pins = package.FixturePins(hashlib.sha256(source).hexdigest(),
                                   base64.b64encode(hashlib.sha256(archive).digest()).decode())
        self.assertRegex(self.inspect(archive=archive, pins=pins, envelope=self.sign(archive, pins)), r'^[0-9a-f]{64}$')


if __name__ == '__main__':
    unittest.main()
