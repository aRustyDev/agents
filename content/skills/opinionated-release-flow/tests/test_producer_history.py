"""Synthetic producer-history contracts; no independent authority is provided."""
import base64
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import traceback
import unittest
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release'))
import job_witness
import github_attempt_reader as attempt_reader
import producer_history as history
import producer_in_progress as observer
import producer_provenance as producer
import receipt
import test_producer_provenance as fixtures
import test_receipt as receipts
import test_github_attempt_reader as readers


def digest(data):
    return 'sha256:' + hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':')).encode('ascii')


class ProducerHistoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.ProducerProvenanceTests.setUpClass()
        cls.tmp = tempfile.TemporaryDirectory()
        cls.private = str(Path(cls.tmp.name) / 'history-private')
        cls.public = str(Path(cls.tmp.name) / 'history-public')
        cls.openssl = fixtures.ProducerProvenanceTests.openssl
        subprocess.run([cls.openssl, 'genpkey', '-algorithm', 'ED25519', '-out', cls.private], check=True, capture_output=True)
        subprocess.run([cls.openssl, 'pkey', '-in', cls.private, '-pubout', '-out', cls.public], check=True, capture_output=True)
        der = subprocess.run([cls.openssl, 'pkey', '-pubin', '-in', cls.public, '-outform', 'DER'], check=True, capture_output=True).stdout
        cls.key = hashlib.sha256(der).hexdigest()
        cls.signer = job_witness.OpenSSLEd25519Signer(cls.private, cls.public, key_sha256=cls.key, openssl=cls.openssl)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()
        fixtures.ProducerProvenanceTests.tearDownClass()

    def setUp(self):
        self.f = fixtures.ProducerProvenanceTests('test_real_signature_exact_attempt_and_bounded_artifact_call')
        self.f.setUp()
        self.pins = history.Pins(digest(self.f.data), self.f.policy)

    def capture(self, graph=lambda *_: True, signer=None):
        with mock.patch.object(observer, '_verify_artifact') as artifact:
            record = history.capture(self.f.data, self.pins, canonical(self.f.envelope), signer or self.signer,
                                     reader=self.f.reader, credential=self.f.credential,
                                     verify_execution_graph=graph, openssl=self.openssl)
            artifact.assert_called_once_with(self.f.policy, self.f.reader, self.f.credential)
            return record

    def verifier(self, record, *, authority=lambda *_: True, pins=None, key=None):
        return history.HistoryVerifier((pins or self.pins,), self.public, key_sha256=key or self.key,
                                       load_record=lambda _: record, verify_history=authority, openssl=self.openssl)

    def test_signed_history_survives_without_fresh_artifact_and_binds_authority(self):
        seen = []
        record = self.capture(graph=lambda policy, observation, evidence: seen.append((observation.run['run_attempt'], evidence)) or True)
        self.assertEqual(seen, [(2, producer.evidence_digest(self.f.policy))] * 2)
        checks = []
        verifier = self.verifier(record, authority=lambda *args: checks.append(args) or True)
        with mock.patch.object(producer, 'verify_provenance', side_effect=AssertionError('unexpected network reread')):
            self.assertTrue(verifier(self.f.data))
        self.assertEqual(checks, [(self.pins, self.f.data, record)])

    def test_substitution_and_signature_tampering_are_denied(self):
        record = self.capture()
        envelope = json.loads(record.envelope)
        sig = bytearray(base64.b64decode(envelope['signature']))
        sig[0] ^= 1
        envelope['signature'] = base64.b64encode(sig).decode('ascii')
        witness = json.loads(record.producer_witness)
        witness['payload']['identity']['run_attempt'] += 1
        bad_records = (None, replace(record, envelope=canonical(envelope)),
                       replace(record, producer_witness=canonical(witness)),
                       replace(record, envelope=record.envelope + b' '),
                       replace(record, producer_witness=record.producer_witness + b' '),
                       replace(record, envelope=b'{"payload":{},"payload":{},"signature":""}'),
                       replace(record, producer_witness=b' ' * (131072 + 1)))
        for bad in bad_records:
            with self.subTest(bad=bad), self.assertRaises(history.HistoryDenied):
                self.verifier(bad)(self.f.data)
        for field, value in (('producer_attempt', 3), ('artifact_id', 26),
                             ('bundle_sha256', 'f' * 64), ('attestation_digest', 'sha256:' + 'f' * 64)):
            altered = dict(self.f.record, **{field: value})
            with self.subTest(field=field), self.assertRaises(history.HistoryDenied):
                self.verifier(record)(receipt.encode_receipt(altered))
        altered_policy = replace(self.f.policy, verifier_sha256='f' * 64)
        with self.assertRaises(history.HistoryDenied):
            self.verifier(record, pins=replace(self.pins, policy=altered_policy))(self.f.data)
        altered_policy = replace(self.f.policy, witness_key_sha256='f' * 64)
        with self.assertRaises(history.HistoryDenied):
            self.verifier(record, pins=replace(self.pins, policy=altered_policy))(self.f.data)

    def test_capture_never_signs_failed_completed_graph_or_artifact(self):
        signer = mock.Mock(wraps=self.signer)
        for failure in ('attempt', 'graph', 'artifact'):
            self.f.job['conclusion'] = 'failure' if failure == 'attempt' else 'success'
            graph = (lambda *_: False) if failure == 'graph' else (lambda *_: True)
            artifact = mock.Mock(side_effect=RuntimeError('synthetic') if failure == 'artifact' else None)
            with self.subTest(failure=failure), mock.patch.object(observer, '_verify_artifact', artifact):
                with self.assertRaises(history.HistoryDenied):
                    history.capture(self.f.data, self.pins, canonical(self.f.envelope), signer,
                                    reader=self.f.reader, credential=self.f.credential,
                                    verify_execution_graph=graph, openssl=self.openssl)
            signer.assert_not_called()

    def test_independent_history_and_freshness_control_is_mandatory(self):
        record = self.capture()
        for result in (False, None, 1):
            with self.subTest(result=result), self.assertRaises(history.HistoryDenied):
                self.verifier(record, authority=lambda *_, result=result: result)(self.f.data)
        with self.assertRaises(history.HistoryDenied):
            self.verifier(record, key='0' * 64)
        with self.assertRaises(history.HistoryDenied):
            history.HistoryVerifier((self.pins,), self.public, key_sha256=self.key,
                                    load_record=lambda _: record, verify_history=None, openssl=self.openssl)
        def failed(*_):
            raise RuntimeError('synthetic-credential-marker')
        with self.assertRaises(history.HistoryDenied) as caught:
            self.verifier(record, authority=failed)(self.f.data)
        self.assertIsNone(caught.exception.__context__)
        self.assertNotIn('synthetic-credential-marker', str(caught.exception))

    def test_ambient_exception_is_not_printed_with_denial(self):
        record = self.capture()
        try:
            raise RuntimeError('synthetic-ambient-secret')
        except RuntimeError:
            with self.assertRaises(history.HistoryDenied) as caught:
                self.verifier(record, authority=lambda *_: False)(self.f.data)
            self.assertTrue(caught.exception.__suppress_context__)
            self.assertNotIn('synthetic-ambient-secret', ''.join(traceback.format_exception(
                type(caught.exception), caught.exception, caught.exception.__traceback__)))

    def test_distinct_h_and_s_need_independent_order_acknowledgment(self):
        candidate = self.capture()
        other = fixtures.ProducerProvenanceTests('test_real_signature_exact_attempt_and_bounded_artifact_call')
        other.setUp()
        other.record = receipts.sample('squash')
        other.record.update(bundle_sha256=hashlib.sha256(other.bundle).hexdigest(),
                            producer_run_id=15, producer_attempt=3,
                            producer_job_id=16, producer_check_run_id=17)
        other.data = receipt.encode_receipt(other.record)
        other.expected = replace(other.expected, run_id=15, run_attempt=3, job_id=16, check_run_id=17)
        other.policy = replace(other.policy, expected_job=other.expected, source_sha=other.record['source_sha'])
        other.envelope = other.sign(other.policy)
        other.run.update(id=15, run_attempt=3)
        other.job.update(id=16, run_id=15, run_attempt=3,
                         check_run_url='https://api.github.com/repos/fixture/repo/check-runs/17')
        other.transport = readers.Transport(other.expected, state='completed_success', mutate=other._mutate_transport)
        other.reader = attempt_reader.GitHubAttemptReader(
            other.expected, hashlib.sha256(readers.WORKFLOW).hexdigest(), other.credential,
            state='completed_success', verify_credential=lambda *_: True,
            clock=lambda: 100, transport=other.transport)
        squash_pins = history.Pins(digest(other.data), other.policy)
        with mock.patch.object(observer, '_verify_artifact'):
            squash = history.capture(other.data, squash_pins, canonical(other.envelope), self.signer,
                                     reader=other.reader, credential=other.credential,
                                     verify_execution_graph=lambda *_: True, openssl=self.openssl)
        records = {self.pins.receipt_digest: candidate, squash_pins.receipt_digest: squash}
        # This synthetic external authority supplies ordering; the library
        # cannot establish durability or a clock by itself.
        order = [self.pins.receipt_digest, squash_pins.receipt_digest]
        authority = lambda pins, raw, record: order == [self.pins.receipt_digest, squash_pins.receipt_digest] and records.get(pins.receipt_digest) == record
        verifier = history.HistoryVerifier((self.pins, squash_pins), self.public, key_sha256=self.key,
                                           load_record=records.__getitem__, verify_history=authority, openssl=self.openssl)
        self.assertTrue(verifier(self.f.data))
        self.assertTrue(verifier(other.data))
        order.reverse()
        with self.assertRaises(history.HistoryDenied):
            verifier(other.data)
        order.reverse()
        records[self.pins.receipt_digest] = squash
        with self.assertRaises(history.HistoryDenied):
            verifier(self.f.data)


if __name__ == '__main__':
    unittest.main()
