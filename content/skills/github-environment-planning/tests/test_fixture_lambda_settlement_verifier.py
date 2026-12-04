import base64
import hashlib
import io
import json
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release-protection'))
import fixture_lambda_settlement_verifier as verifier

ARN = 'arn:aws:lambda:us-east-1:222222222222:function:fixture-verifier:17'


class Client:
    def __init__(self):
        self.calls = []
        self.override = None
        self.fail = False
        self.meta = SimpleNamespace(config=SimpleNamespace(retries={'total_max_attempts': 1}))

    def invoke(self, **args):
        self.calls.append(args)
        if self.fail:
            raise TimeoutError('lost response')
        req = json.loads(args['Payload'])
        value = {'version': 1, 'result': 'verified', 'evidence_sha256': req['evidence_sha256'],
                 'report_sha256': 'a' * 64, 'report_ref': 'report/immutable-123'}
        result = {'StatusCode': 200, 'ExecutedVersion': '17', 'ResponseMetadata':
                  {'HTTPStatusCode': 200, 'RetryAttempts': 0}, 'Payload': io.BytesIO(verifier._json(value))}
        if self.override:
            self.override(result)
        return result


class VerifierTests(unittest.TestCase):
    def setUp(self):
        self.client = Client()
        self.retained = []
        def confirm(*args):
            self.retained.append(args)
            return True
        self.adapter = verifier.LambdaSettlementVerifier(self.client, function_arn=ARN,
            runtime_account_id='111111111111', confirm_retained=confirm)

    def test_exact_version_and_retained_receipt(self):
        streams = []
        self.client.override = lambda result: streams.append(result['Payload'])
        raw = self.adapter(b'fixture evidence')
        result = json.loads(raw)
        self.assertEqual(result['evidence_sha256'], hashlib.sha256(b'fixture evidence').hexdigest())
        self.assertEqual(self.retained[0][-1], raw)
        self.assertEqual(self.client.calls[0]['FunctionName'], ARN)
        self.assertEqual(self.client.calls[0]['InvocationType'], 'RequestResponse')
        self.assertEqual(len(self.client.calls), 1)
        self.assertTrue(streams[0].closed)

    def test_managed_runtime_base64_preserves_exact_receipt_bytes(self):
        receipts = []

        def managed(result):
            with result['Payload'] as stream:
                receipts.append(stream.read())
            result['Payload'] = io.BytesIO(verifier._json(base64.b64encode(receipts[0]).decode('ascii')))

        self.client.override = managed
        receipt = self.adapter(b'fixture evidence')
        self.assertEqual(receipt, receipts[0])
        self.assertEqual(self.retained[0][-1], receipt)
        self.assertEqual(len(self.client.calls), 1)

    def test_managed_runtime_requires_canonical_inner_receipt(self):
        def managed(result):
            with result['Payload'] as stream:
                raw = b' ' + stream.read()
            result['Payload'] = io.BytesIO(verifier._json(base64.b64encode(raw).decode('ascii')))

        self.client.override = managed
        with self.assertRaises(verifier.SettlementVerifierError):
            self.adapter(b'fixture evidence')
        self.assertFalse(self.retained)

    def test_alias_latest_and_same_account_are_rejected(self):
        for arn in (ARN.rsplit(':', 1)[0] + ':$LATEST', ARN.rsplit(':', 1)[0] + ':prod',
                    ARN.rsplit(':', 1)[0], ARN.replace('222222222222', '111111111111')):
            with self.assertRaises(verifier.SettlementVerifierError):
                verifier.LambdaSettlementVerifier(self.client, function_arn=arn,
                    runtime_account_id='111111111111', confirm_retained=lambda *a: True)

    def test_bad_result_or_retention_denies(self):
        mutations = [lambda r: r.update(StatusCode=204), lambda r: r.update(ExecutedVersion='18'),
                     lambda r: r.update(FunctionError='Unhandled'),
                     lambda r: r['ResponseMetadata'].update(RetryAttempts=1),
                     lambda r: r.update(Payload=io.BytesIO(b'{"version":1,"version":1}')),
                     lambda r: r.update(Payload=io.BytesIO(b'x' * 16385))]
        for mutate in mutations:
            self.client.override = mutate
            with self.subTest(mutate=mutate), self.assertRaises(verifier.SettlementVerifierError):
                self.adapter(b'evidence')
        self.client.override = None
        self.adapter._confirm = lambda *a: False
        with self.assertRaises(verifier.SettlementVerifierError):
            self.adapter(b'evidence')

    def test_lost_response_does_not_retry(self):
        self.client.fail = True
        with self.assertRaises(verifier.SettlementVerifierError):
            self.adapter(b'evidence')
        self.assertEqual(len(self.client.calls), 1)
        self.assertEqual(self.retained, [])

    def test_wrong_evidence_or_nonliteral_retention_does_not_authorize(self):
        def wrong(result):
            value = json.loads(result['Payload'].read())
            value['evidence_sha256'] = 'b' * 64
            result['Payload'] = io.BytesIO(verifier._json(value))
        self.client.override = wrong
        with self.assertRaises(verifier.SettlementVerifierError):
            self.adapter(b'evidence')

    def test_sdk_retry_configuration_is_required_and_rechecked(self):
        for config in ({}, {'total_max_attempts': 2}, {'total_max_attempts': True},
                       {'total_max_attempts': 1, 'max_attempts': 1}):
            self.client.meta.config.retries = config
            with self.assertRaises(verifier.SettlementVerifierError):
                self.adapter(b'evidence')
        self.assertEqual(self.client.calls, [])
        with self.assertRaises(verifier.SettlementVerifierError):
            verifier.LambdaSettlementVerifier(self.client, function_arn=ARN,
                runtime_account_id='111111111111', confirm_retained=lambda *a: True)

    def test_short_read_followed_by_junk_is_rejected_and_closed(self):
        streams = []
        class ShortStream(io.BytesIO):
            def read(self, size=-1):
                return super().read(min(size, self.first)) if self.first else super().read(size)
        def mutate(result):
            raw = result['Payload'].read()
            stream = ShortStream(raw + b'junk')
            stream.first = len(raw)
            streams.append(stream)
            result['Payload'] = stream
        self.client.override = mutate
        with self.assertRaises(verifier.SettlementVerifierError):
            self.adapter(b'evidence')
        self.assertTrue(streams[0].closed)
        self.assertEqual(self.retained, [])

    def test_failure_metadata_still_closes_payload(self):
        streams = []
        def mutate(result):
            streams.append(result['Payload'])
            result['StatusCode'] = 500
        self.client.override = mutate
        with self.assertRaises(verifier.SettlementVerifierError):
            self.adapter(b'evidence')
        self.assertTrue(streams[0].closed)
        self.assertEqual(self.retained, [])
        self.client.override = None
        self.adapter._confirm = lambda *args: 1
        with self.assertRaises(verifier.SettlementVerifierError):
            self.adapter(b'evidence')


if __name__ == '__main__':
    unittest.main()
