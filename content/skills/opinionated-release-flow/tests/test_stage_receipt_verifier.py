import base64
import copy
from dataclasses import asdict, replace
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import traceback
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'assets/release'))
import job_witness
import receipt
import stage_receipt_verifier as verifier
from test_receipt import sample


class StageReceiptVerifierTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.openssl = '/opt/homebrew/bin/openssl' if Path('/opt/homebrew/bin/openssl').exists() else shutil.which('openssl')
        if not cls.openssl:
            raise unittest.SkipTest('OpenSSL is unavailable')
        cls.private = str(Path(cls.tmp.name) / 'witness-private.pem')
        cls.public = str(Path(cls.tmp.name) / 'witness-public.pem')
        cls.other_private = str(Path(cls.tmp.name) / 'other-private.pem')
        cls.other_public = str(Path(cls.tmp.name) / 'other-public.pem')
        for private, public in ((cls.private, cls.public), (cls.other_private, cls.other_public)):
            subprocess.run([cls.openssl, 'genpkey', '-algorithm', 'ED25519', '-out', private],
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run([cls.openssl, 'pkey', '-in', private, '-pubout', '-out', public],
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        cls.key_sha256 = hashlib.sha256(subprocess.check_output([cls.openssl, 'pkey', '-pubin', '-in', cls.public, '-outform', 'DER'])).hexdigest()
        cls.signer = job_witness.OpenSSLEd25519Signer(cls.private, cls.public, key_sha256=cls.key_sha256, openssl=cls.openssl)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.record = sample('candidate')
        self.data = receipt.encode_receipt(self.record)
        self.expected = job_witness.ExpectedJob(
            repository='fixture/repo', repository_id=100, workflow_id=21,
            workflow_ref='fixture/repo/.github/workflows/stage.yml@refs/heads/main',
            workflow_sha='0' * 40, ref='refs/heads/main', sha='9' * 40,
            event_name='workflow_dispatch', run_id=24, run_attempt=3,
            job_id=22, check_run_id=23, job_name='stage', environment='stage')
        self.run = {'id': 24, 'run_attempt': 3, 'workflow_id': 21, 'head_sha': '9' * 40,
                    'event': 'workflow_dispatch', 'head_branch': 'main',
                    'path': '.github/workflows/stage.yml', 'status': 'completed', 'conclusion': 'success',
                    'repository': {'id': 100, 'full_name': 'fixture/repo'},
                    'head_repository': {'id': 100, 'full_name': 'fixture/repo'}}
        self.job = {'id': 22, 'run_id': 24, 'run_attempt': 3, 'head_sha': '9' * 40,
                    'check_run_url': 'https://api.github.com/repos/fixture/repo/check-runs/23',
                    'name': 'stage', 'status': 'completed', 'conclusion': 'success'}
        self.jobs = [self.job]
        self.complete = True
        self.calls = []
        self.envelope = self.sign(self.data, self.expected)

    def sign(self, data, expected):
        digest = 'sha256:' + hashlib.sha256(data).hexdigest()
        payload = {'type': job_witness.WITNESS_TYPE, 'version': 1,
                   'receipt_digest': digest, 'identity': asdict(expected),
                   'nonce': 'd' * 64, 'issued_at': 100}
        signature = self.signer(job_witness._canonical(payload))
        return {'payload': payload, 'signature': base64.b64encode(signature).decode('ascii')}

    def lookup(self, expected):
        self.calls.append(('lookup', expected))
        listing = SimpleNamespace(complete=self.complete, run_id=24, attempt=3,
                                  total_count=len(self.jobs), jobs=copy.deepcopy(self.jobs))
        return job_witness.AttemptObservation(copy.deepcopy(self.run), listing)

    def control(self, name):
        def check(data):
            self.calls.append((name, data))
            return True
        return check

    def verify(self, data=None, envelope=None, expected=None, public=None, **overrides):
        args = dict(lookup_completed_attempt=self.lookup, verify_provenance=self.control('provenance'),
                    verify_target=self.control('target'), key_sha256=self.key_sha256, openssl=self.openssl)
        args.update(overrides)
        return verifier.verify_stage_receipt(self.data if data is None else data,
                                             self.envelope if envelope is None else envelope,
                                             self.expected if expected is None else expected,
                                             self.public if public is None else public, **args)

    def test_valid_signed_identity_and_exact_completed_attempt(self):
        self.assertTrue(self.verify())
        self.assertEqual([call[0] for call in self.calls], ['lookup', 'provenance', 'target'])
        self.assertEqual(self.calls[1][1], self.data)
        self.assertEqual(self.calls[2][1], self.data)

    def test_witness_key_pin_is_required_and_wrong_pin_fails_before_callbacks(self):
        with self.assertRaises(TypeError):
            verifier.verify_stage_receipt(self.data, self.envelope, self.expected, self.public,
                lookup_completed_attempt=self.lookup, verify_provenance=self.control('provenance'),
                verify_target=self.control('target'), openssl=self.openssl)
        for pin in (None, '0' * 64):
            with self.subTest(pin=pin), self.assertRaises(verifier.StageReceiptDenied):
                self.verify(key_sha256=pin)
        self.assertEqual(self.calls, [])

    def test_receipt_must_match_every_independently_pinned_stage_identity(self):
        for field, bad in (('repository_id', 101), ('base_ref', 'refs/heads/other'),
                           ('stage_workflow', '.github/workflows/other.yml'), ('stage_workflow_id', 99),
                           ('stage_controller_sha', '8' * 40), ('stage_workflow_sha', '7' * 40),
                           ('stage_run_id', 25), ('stage_attempt', 4),
                           ('stage_job_id', 99), ('stage_check_run_id', 99)):
            changed = copy.deepcopy(self.record)
            changed[field] = bad
            if field == 'repository_id':
                changed['base_repository_id'] = bad
                changed['head_repository_id'] = bad
            with self.subTest(field=field), self.assertRaises(verifier.StageReceiptDenied):
                self.verify(data=receipt.encode_receipt(changed))
        self.assertEqual(self.calls, [])

    def test_witness_signature_binds_exact_canonical_receipt_and_actual_signer(self):
        changed = copy.deepcopy(self.record)
        changed['target_version'] = '43'
        changed_data = receipt.encode_receipt(changed)
        sibling = replace(self.expected, check_run_id=24, job_id=25)
        for data, envelope, public in (
            (changed_data, self.envelope, self.public),
            (self.data, self.sign(self.data, sibling), self.public),
            (self.data, self.envelope, self.other_public),
            (self.data + b'\n', self.envelope, self.public),
        ):
            with self.subTest(data=data[:40], public=public), self.assertRaises(verifier.StageReceiptDenied):
                self.verify(data=data, envelope=envelope, public=public)
        self.assertEqual(self.calls, [])

    def test_completed_successful_exact_run_and_job_are_mandatory(self):
        run_variants = [('id', 25), ('run_attempt', 2), ('workflow_id', 22),
                        ('head_sha', '8' * 40), ('event', 'push'), ('head_branch', 'other'),
                        ('path', '.github/workflows/other.yml'), ('status', 'in_progress'),
                        ('conclusion', 'failure'), ('conclusion', None),
                        ('repository', {'id': 100, 'full_name': 'wrong/repo'}),
                        ('head_repository', {'id': 101, 'full_name': 'fixture/repo'})]
        for field, bad in run_variants:
            self.setUp()
            self.run[field] = bad
            with self.subTest(field=field), self.assertRaises(verifier.StageReceiptDenied):
                self.verify()
            self.assertEqual([x[0] for x in self.calls], ['lookup'])
        for field, bad in (('id', 99), ('run_attempt', 2), ('head_sha', '8' * 40),
                           ('check_run_url', 'https://api.github.com/repos/fixture/repo/check-runs/24'),
                           ('name', 'sibling'), ('status', 'in_progress'), ('conclusion', 'cancelled')):
            self.setUp()
            self.job[field] = bad
            with self.subTest(field=field), self.assertRaises(verifier.StageReceiptDenied):
                self.verify()
        self.setUp()
        self.complete = False
        with self.assertRaises(verifier.StageReceiptDenied):
            self.verify()
        self.setUp()
        self.jobs = [self.job, copy.deepcopy(self.job)]
        with self.assertRaises(verifier.StageReceiptDenied):
            self.verify()

    def test_hostile_lookup_result_cannot_leak_during_attempt_validation(self):
        sentinel = 'synthetic-secret-from-observation'
        for error_type in (OSError, verifier.StageReceiptDenied):
            class HostileRun(dict):
                def get(self, key, default=None):
                    raise error_type(sentinel)
            def lookup(expected):
                observed = self.lookup(expected)
                return job_witness.AttemptObservation(HostileRun(observed.run), observed.listing)
            with self.subTest(error_type=error_type):
                try:
                    self.verify(lookup_completed_attempt=lookup)
                except verifier.StageReceiptDenied as exc:
                    self.assertIsNone(exc.__cause__)
                    self.assertIsNone(exc.__context__)
                    self.assertNotIn(sentinel, traceback.format_exc())
                else:
                    self.fail('Expected denial')

    def test_ambient_exception_does_not_leak_on_false_control_result(self):
        sentinel = 'synthetic-ambient-secret'
        def fail(*_):
            return False
        for name in ('lookup_completed_attempt', 'verify_provenance', 'verify_target'):
            with self.subTest(name=name):
                try:
                    raise ValueError(sentinel)
                except ValueError:
                    try:
                        self.verify(**{name: fail})
                    except verifier.StageReceiptDenied as exc:
                        self.assertTrue(exc.__suppress_context__)
                        self.assertNotIn(sentinel, traceback.format_exc())
                    else:
                        self.fail('Expected denial')

    def test_ambient_exception_does_not_leak_through_callback_denial(self):
        sentinel = 'synthetic-ambient-secret'
        def fail(*_):
            raise OSError('synthetic-callback-failure')
        for name in ('lookup_completed_attempt', 'verify_provenance', 'verify_target'):
            with self.subTest(name=name):
                try:
                    raise ValueError(sentinel)
                except ValueError:
                    try:
                        self.verify(**{name: fail})
                    except verifier.StageReceiptDenied as exc:
                        self.assertIsNone(exc.__cause__)
                        self.assertTrue(exc.__suppress_context__)
                        self.assertNotIn(sentinel, traceback.format_exc())
                    else:
                        self.fail('Expected denial')

    def test_callback_errors_do_not_leak_through_denial_traceback(self):
        sentinel = 'synthetic-secret-from-callback'
        for name in ('lookup_completed_attempt', 'verify_provenance', 'verify_target'):
            for error_type in (OSError, verifier.StageReceiptDenied):
                def fail(*_):
                    try:
                        raise ValueError(sentinel + '-inner')
                    except ValueError as error:
                        raise error_type(sentinel + '-outer') from error
                with self.subTest(name=name, error_type=error_type):
                    try:
                        self.verify(**{name: fail})
                    except verifier.StageReceiptDenied as exc:
                        self.assertIsNone(exc.__cause__)
                        self.assertIsNone(exc.__context__)
                        self.assertNotIn(sentinel, traceback.format_exc())
                    else:
                        self.fail('Expected denial')

    def test_target_and_provenance_are_required_and_literal_true(self):
        for name in ('verify_target', 'verify_provenance'):
            for value in (None, False, 1, 'yes'):
                with self.subTest(name=name, value=value):
                    control = None if value is None else (lambda _, result=value: result)
                    with self.assertRaises(verifier.StageReceiptDenied):
                        self.verify(**{name: control})
        with self.assertRaises(verifier.StageReceiptDenied):
            self.verify(lookup_completed_attempt=lambda _: (_ for _ in ()).throw(OSError('unavailable')))


if __name__ == '__main__':
    unittest.main()
