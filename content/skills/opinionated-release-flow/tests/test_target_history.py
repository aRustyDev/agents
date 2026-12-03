"""Synthetic history contracts using actual Ed25519 signatures."""
from dataclasses import replace
import base64
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release'))
import job_witness
import lambda_target
import receipt
import target_history as history
import release_pair
from test_receipt import sample
import test_release_pair


def enc(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':')).encode('ascii')


def dig(value):
    return 'sha256:' + hashlib.sha256(value).hexdigest()


class HistoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.openssl = next((p for p in ('/opt/homebrew/bin/openssl', '/usr/local/bin/openssl', shutil.which('openssl'))
                            if p and Path(p).is_file()), None)
        if not cls.openssl:
            raise unittest.SkipTest('OpenSSL unavailable')
        cls.tmp = tempfile.TemporaryDirectory()
        private = str(Path(cls.tmp.name) / 'private')
        cls.public = str(Path(cls.tmp.name) / 'public')
        subprocess.run([cls.openssl, 'genpkey', '-algorithm', 'ED25519', '-out', private], check=True, capture_output=True)
        subprocess.run([cls.openssl, 'pkey', '-in', private, '-pubout', '-out', cls.public], check=True, capture_output=True)
        der = subprocess.run([cls.openssl, 'pkey', '-pubin', '-in', cls.public, '-outform', 'DER'], check=True, capture_output=True).stdout
        cls.fingerprint = hashlib.sha256(der).hexdigest()
        cls.signer = staticmethod(job_witness.OpenSSLEd25519Signer(private, cls.public, key_sha256=cls.fingerprint, openssl=cls.openssl))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def material(self, value, version):
        arn = 'arn:aws:lambda:us-east-1:123456789012:function:synthetic'
        policy = lambda_target.TargetPolicy(arn, 'stage', version, value['bundle_sha256'])
        observed = lambda_target.TargetObservation(arn, arn + ':stage', 'alias-' + version, version, value['bundle_sha256'], 2, 'config-' + version, None)
        observation = history.observation_bytes(policy, observed)
        suite = enc({'schema': 'repo-init.target-integration.v2', 'observation_digest': dig(observation),
                     'cases': [{'name': name, 'result': 'success', 'executed_version': version,
                                'request_sha256': hashlib.sha256((name + '-request').encode()).hexdigest(),
                                'response_sha256': hashlib.sha256(name.encode()).hexdigest()} for name in ('health', 'identity')]})
        value.update(target=arn + ':stage', target_version=version, target_observation_digest=dig(observation), integration_evidence_digest=dig(suite))
        raw = receipt.encode_receipt(value)
        pins = history.Pins(dig(raw), value['repository_id'], value['pull_request'], value['mode'], value['source_sha'],
            value['stage_workflow_id'], value['stage_run_id'], value['stage_attempt'], value['stage_job_id'],
            value['stage_check_run_id'], value['target'], version, 'alias-' + version, 'config-' + version,
            value['bundle_sha256'], tuple((name, hashlib.sha256((name + '-request').encode()).hexdigest(),
                                            hashlib.sha256(name.encode()).hexdigest())
                                           for name in ('health', 'identity')))
        signature = history.sign_record(raw, observation, suite, pins, self.signer,
                                        verify_observation=lambda *_: True, verify_integration=lambda *_: True)
        return raw, pins, history.HistoryRecord(signature, observation, suite)

    def verifier(self, items, authority=lambda *_: True, loader=None):
        records = {p.receipt_digest: r for _, p, r in items}
        return history.HistoryVerifier(tuple(p for _, p, _ in items), self.public, key_sha256=self.fingerprint,
            load_record=loader or records.__getitem__, verify_history=authority, openssl=self.openssl)

    def test_retains_both_and_rejects_substitutions(self):
        h = self.material(sample('candidate'), '42')
        s = self.material(sample('squash'), '43')
        verifier = self.verifier((h, s))
        self.assertTrue(verifier(h[0]))
        self.assertTrue(verifier(s[0]))
        envelope = json.loads(h[2].envelope)
        signature = bytearray(base64.b64decode(envelope['signature']))
        signature[0] ^= 1
        envelope['signature'] = base64.b64encode(signature).decode('ascii')
        for bad in (None, s[2], replace(h[2], observation=h[2].observation + b' '),
                    replace(h[2], integration=h[2].integration + b' '), replace(h[2], envelope=s[2].envelope),
                    replace(h[2], envelope=enc(envelope))):
            with self.subTest(bad=bad), self.assertRaises(history.HistoryDenied):
                self.verifier((h, s), loader=lambda _: bad)(h[0])
        changed = sample('candidate')
        changed['stage_attempt'] += 1
        with self.assertRaises(history.HistoryDenied):
            verifier(receipt.encode_receipt(changed))

    def test_authority_and_key_are_required(self):
        h = self.material(sample('candidate'), '42')
        for verdict in (False, None, 1):
            with self.subTest(verdict=verdict), self.assertRaises(history.HistoryDenied):
                self.verifier((h,), authority=lambda *_, v=verdict: v)(h[0])
        def unavailable(*_):
            raise OSError('unavailable')
        with self.assertRaises(history.HistoryDenied):
            self.verifier((h,), authority=unavailable)(h[0])
        with self.assertRaises(history.HistoryDenied):
            history.HistoryVerifier((h[1],), self.public, key_sha256='0' * 64,
                load_record=lambda _: h[2], verify_history=lambda *_: True, openssl=self.openssl)

    def test_signing_requires_suite_and_independent_controls(self):
        raw, pins, record = self.material(sample('candidate'), '42')
        for field, bad in [('name', 'other'), ('result', 'failure'), ('executed_version', '43'),
                           ('request_sha256', '0' * 64), ('response_sha256', '0' * 64),
                           ('response_sha256', 'x' * 64)]:
            suite = json.loads(record.integration)
            suite['cases'][0][field] = bad
            modified = enc(suite)
            value = receipt.parse_receipt(raw)
            value['integration_evidence_digest'] = dig(modified)
            new_raw = receipt.encode_receipt(value)
            new_pins = replace(pins, receipt_digest=dig(new_raw))
            with self.subTest(field=field), self.assertRaises(history.HistoryDenied):
                history.sign_record(new_raw, record.observation, modified, new_pins, self.signer,
                                    verify_observation=lambda *_: True, verify_integration=lambda *_: True)
        for field in ('verify_observation', 'verify_integration'):
            controls = dict(verify_observation=lambda *_: True, verify_integration=lambda *_: True)
            controls[field] = lambda *_: 1
            with self.assertRaises(history.HistoryDenied):
                history.sign_record(raw, record.observation, record.integration, pins, self.signer, **controls)

    def test_v1_evidence_and_name_only_or_ambiguous_pins_are_denied(self):
        raw, pins, record = self.material(sample('candidate'), '42')
        old = json.loads(record.integration)
        old['schema'] = 'repo-init.target-integration.v1'
        for case in old['cases']:
            del case['request_sha256']
        old_bytes = enc(old)
        value = receipt.parse_receipt(raw)
        value['integration_evidence_digest'] = dig(old_bytes)
        old_raw = receipt.encode_receipt(value)
        with self.assertRaises(history.HistoryDenied):
            history.sign_record(old_raw, record.observation, old_bytes,
                                replace(pins, receipt_digest=dig(old_raw)), self.signer,
                                verify_observation=lambda *_: True, verify_integration=lambda *_: True)
        duplicate = (pins.expected_tests[0], pins.expected_tests[0])
        for tests in (('health', 'identity'), duplicate, pins.expected_tests[::-1],
                      (('health', 'x' * 64, '0' * 64),)):
            with self.subTest(tests=tests), self.assertRaises(history.HistoryDenied):
                history.HistoryVerifier((replace(pins, expected_tests=tests),), self.public,
                    key_sha256=self.fingerprint, load_record=lambda _: record,
                    verify_history=lambda *_: True, openssl=self.openssl)

    def test_independently_changed_request_or_response_pin_denies_retained_record(self):
        raw, pins, record = self.material(sample('candidate'), '42')
        for field in (1, 2):
            first = list(pins.expected_tests[0])
            first[field] = '0' * 64
            changed = replace(pins, expected_tests=(tuple(first), pins.expected_tests[1]))
            with self.subTest(field=field), self.assertRaises(history.HistoryDenied):
                self.verifier(((raw, changed, record),))(raw)

    def test_signed_legacy_history_schema_is_not_accepted(self):
        raw, pins, record = self.material(sample('candidate'), '42')
        envelope = json.loads(record.envelope)
        envelope['payload']['schema'] = 'repo-init.target-history.v1'
        envelope['signature'] = base64.b64encode(self.signer(enc(envelope['payload']))).decode('ascii')
        legacy = replace(record, envelope=enc(envelope))
        with self.assertRaises(history.HistoryDenied):
            self.verifier(((raw, pins, legacy),))(raw)

    def test_pair_requires_both_historical_records(self):
        case = test_release_pair.ReleasePairTests('test_different_candidate_inventory_is_allowed_and_stable_bytes_are_preserved')
        case.setUp()
        h = self.material(case.candidate, '42')
        s = self.material(case.squash, '43')
        case.policy = replace(case.policy, target=case.candidate['target'])
        self.assertIsInstance(case.run_pair(candidate=h[0], squash=s[0], verify_target=self.verifier((h, s))), release_pair.VerifiedPair)
        broken = self.verifier((h, s), loader=lambda key: h[2] if key == h[1].receipt_digest else None)
        with self.assertRaises(release_pair.PairDenied):
            case.run_pair(candidate=h[0], squash=s[0], verify_target=broken)

    def test_callback_exceptions_do_not_remain_as_cause_or_context(self):
        raw, pins, record = self.material(sample('candidate'), '42')
        def fail(*_):
            raise RuntimeError('SYNTHETIC_SECRET')
        calls = [
            lambda: history.sign_record(raw, record.observation, record.integration, pins, self.signer,
                                        verify_observation=fail, verify_integration=lambda *_: True),
            lambda: self.verifier(((raw, pins, record),), authority=fail)(raw),
            lambda: self.verifier(((raw, pins, record),), loader=fail)(raw),
        ]
        for call in calls:
            with self.subTest(call=call), self.assertRaises(history.HistoryDenied) as error:
                call()
            self.assertIsNone(error.exception.__cause__)
            self.assertIsNone(error.exception.__context__)
        with mock.patch.object(history.job_witness, '_pinned_public_der', side_effect=RuntimeError('SYNTHETIC_SECRET')):
            with self.assertRaises(history.HistoryDenied) as error:
                self.verifier(((raw, pins, record),))
            self.assertIsNone(error.exception.__context__)
        with mock.patch.object(history.lambda_target, '_validate_policy', side_effect=RuntimeError('SYNTHETIC_SECRET')):
            with self.assertRaises(history.HistoryDenied) as error:
                history.observation_bytes(None, None)
            self.assertIsNone(error.exception.__context__)

    def test_malformed_target_and_suite_cannot_be_signed_even_when_pinned(self):
        raw, pins, record = self.material(sample('candidate'), '42')
        for function, alias in [('invalid', 'stage'),
                                ('arn:aws:lambda:us-east-1:123456789012:function:synthetic', '1'),
                                ('arn:aws:lambda:us-east-1:123456789012:function:synthetic', 'one:two')]:
            obs = json.loads(record.observation)
            obs['function_arn'], obs['alias_arn'] = function, function + ':' + alias
            observation = enc(obs)
            suite = json.loads(record.integration)
            suite['observation_digest'] = dig(observation)
            integration = enc(suite)
            value = receipt.parse_receipt(raw)
            value.update(target=obs['alias_arn'], target_observation_digest=dig(observation),
                         integration_evidence_digest=dig(integration))
            raw_changed = receipt.encode_receipt(value)
            pins_changed = replace(pins, receipt_digest=dig(raw_changed), target=obs['alias_arn'])
            with self.subTest(function=function, alias=alias), self.assertRaises(history.HistoryDenied):
                history.sign_record(raw_changed, observation, integration, pins_changed, self.signer,
                                    verify_observation=lambda *_: True, verify_integration=lambda *_: True)

        suite = json.loads(record.integration)
        suite['cases'].pop()
        integration = enc(suite)
        value = receipt.parse_receipt(raw)
        value['integration_evidence_digest'] = dig(integration)
        raw_changed = receipt.encode_receipt(value)
        with self.assertRaises(history.HistoryDenied):
            history.sign_record(raw_changed, record.observation, integration,
                                replace(pins, receipt_digest=dig(raw_changed)), self.signer,
                                verify_observation=lambda *_: True, verify_integration=lambda *_: True)
