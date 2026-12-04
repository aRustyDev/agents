"""Offline suite tests; these do not establish AWS or authority isolation."""
import base64
import copy
import hashlib
import io
import json
from pathlib import Path
import sys
import traceback
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release'))
import lambda_integration as suite
import lambda_target
import receipt
import target_history
from test_receipt import sample

ARN = 'arn:aws:lambda:us-east-1:123456789012:function:synthetic'
DIGEST = 'd' * 64
POLICY = lambda_target.TargetPolicy(ARN, 'stage', '42', DIGEST)


def digest(data):
    return hashlib.sha256(data).hexdigest()


CASES = tuple(suite.Case(name, payload, digest(payload), digest(response)) for name, payload, response in (
    ('health', b'health-request', b'health-ok'), ('identity', b'identity-request', b'identity-ok')))


class FakeLambda:
    def __init__(self):
        self.alias = {'AliasArn': ARN + ':stage', 'Name': 'stage', 'FunctionVersion': '42',
                      'RevisionId': 'alias-42', 'RoutingConfig': {'AdditionalVersionWeights': {}}}
        self.configuration = {'FunctionArn': ARN + ':42', 'Version': '42', 'PackageType': 'Zip',
                              'State': 'Active', 'LastUpdateStatus': 'Successful', 'Runtime': 'python3.12',
                              'Handler': 'index.handler', 'Role': 'arn:aws:iam::123456789012:role/test',
                              'RevisionId': 'config-42', 'CodeSha256': base64.b64encode(bytes.fromhex(DIGEST)).decode()}
        self.responses = [dict(StatusCode=200, ExecutedVersion='42', Payload=io.BytesIO(value))
                          for value in (b'health-ok', b'identity-ok')]
        self.calls = []

    def get_alias(self, **kwargs):
        return copy.deepcopy(self.alias)

    def get_function_configuration(self, **kwargs):
        return copy.deepcopy(self.configuration)

    def invoke(self, **kwargs):
        self.calls.append(kwargs)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


class SuiteTests(unittest.TestCase):
    def setUp(self):
        self.client = FakeLambda()

    def observe(self, cases=CASES, verifier=lambda *_: True):
        return suite.observe_suite(POLICY, self.client, cases, verify_configuration=verifier)

    def test_exact_once_and_output_is_accepted_by_history_contract(self):
        result = self.observe()
        self.assertEqual(self.client.calls, [
            {'FunctionName': ARN + ':stage', 'InvocationType': 'RequestResponse', 'Payload': case.payload}
            for case in CASES])
        self.assertEqual(result.observation.invocation_count, 2)
        data = json.loads(result.integration_bytes)
        self.assertEqual(data['observation_digest'], 'sha256:' + digest(result.observation_bytes))
        self.assertEqual(data['cases'], [dict(name=case.name, result='success', executed_version='42',
                                               request_sha256=case.request_sha256,
                                               response_sha256=case.response_sha256) for case in CASES])
        self.assertNotIn(b'health-ok', result.integration_bytes)
        value = sample()
        value.update(target=ARN + ':stage', target_version='42', bundle_sha256=DIGEST,
                     target_observation_digest='sha256:' + digest(result.observation_bytes),
                     integration_evidence_digest='sha256:' + digest(result.integration_bytes))
        raw = receipt.encode_receipt(value)
        pins = target_history.Pins('sha256:' + digest(raw), value['repository_id'], value['pull_request'],
            value['mode'], value['source_sha'], value['stage_workflow_id'], value['stage_run_id'],
            value['stage_attempt'], value['stage_job_id'], value['stage_check_run_id'], value['target'],
            '42', 'alias-42', 'config-42', DIGEST,
            tuple((c.name, c.request_sha256, c.response_sha256) for c in CASES))
        record = target_history.HistoryRecord(b'', result.observation_bytes, result.integration_bytes)
        self.assertEqual(target_history._validate(raw, record, pins)['receipt_digest'], 'sha256:' + digest(raw))
        self.assertEqual(len(self.client.calls), 2, 'history serialization must not invoke again')

    def test_changed_reviewed_request_changes_retained_suite_evidence(self):
        original = self.observe()
        changed_payload = b'other-nonsecret-health-request'
        changed_cases = (suite.Case(CASES[0].name, changed_payload, digest(changed_payload),
                                    CASES[0].response_sha256), CASES[1])
        changed = suite.observe_suite(POLICY, FakeLambda(), changed_cases,
                                      verify_configuration=lambda *_: True)
        self.assertNotEqual(original.integration_bytes, changed.integration_bytes)
        self.assertEqual(json.loads(changed.integration_bytes)['cases'][0]['request_sha256'],
                         digest(changed_payload))

    def test_invalid_case_pins_and_order_deny_before_any_aws_call(self):
        invalid = [(), list(CASES), CASES[::-1], (CASES[0], CASES[0]),
                   (suite.Case('health', b'changed', CASES[0].request_sha256, CASES[0].response_sha256),),
                   (suite.Case('bad name', b'', digest(b''), digest(b'')),),
                   (suite.Case('health', b'x' * 65537, digest(b'x' * 65537), digest(b'')),)]
        for cases in invalid:
            with self.subTest(cases=type(cases)), self.assertRaises(suite.IntegrationDenied):
                self.observe(cases)
        self.assertEqual(self.client.calls, [])

    def test_bad_invoke_results_deny_and_do_not_run_later_cases(self):
        for change in ({'StatusCode': 500}, {'StatusCode': True}, {'ExecutedVersion': '43'},
                       {'FunctionError': 'Handled'}, {'Payload': io.BytesIO(b'wrong')},
                       {'Payload': io.BytesIO(b'x' * 65537)}, {'Payload': None}):
            with self.subTest(fields=tuple(change)):
                self.client = FakeLambda()
                self.client.responses[0].update(change)
                with self.assertRaises(suite.IntegrationDenied):
                    self.observe()
                self.assertEqual(len(self.client.calls), 1)

    def test_total_request_and_response_limits_and_fragmented_reads(self):
        payload = b'x' * 65536
        oversized = tuple(suite.Case('case%02d' % i, payload, digest(payload), digest(b''))
                          for i in range(17))
        with self.assertRaises(suite.IntegrationDenied):
            self.observe(oversized)
        self.assertEqual(self.client.calls, [])

        class Fragmented(io.BytesIO):
            def read(self, count=-1):
                return super().read(min(count, 2))

        self.client.responses[0]['Payload'] = Fragmented(b'health-ok')
        self.observe()
        self.assertEqual(len(self.client.calls), 2)

        self.client = FakeLambda()
        body = b'x' * 65536
        cases = tuple(suite.Case('case%02d' % i, b'', digest(b''), digest(body)) for i in range(17))
        self.client.responses = [dict(StatusCode=200, ExecutedVersion='42', Payload=io.BytesIO(body))
                                 for _ in cases]
        with self.assertRaises(suite.IntegrationDenied):
            self.observe(cases)
        self.assertEqual(len(self.client.calls), 17)

    def test_failure_or_configuration_drift_never_returns_partial_evidence(self):
        self.client.responses[1] = RuntimeError('sensitive-provider-error')
        try:
            self.observe()
        except suite.IntegrationDenied as error:
            self.assertIsNone(error.__context__)
            self.assertNotIn('sensitive-provider-error', ''.join(traceback.format_exception(type(error), error, error.__traceback__)))
        else:
            self.fail('provider failure returned evidence')
        self.client = FakeLambda()
        config = self.client.get_function_configuration
        changed = copy.deepcopy(self.client.configuration)
        changed['RevisionId'] = 'config-other'
        with mock.patch.object(self.client, 'get_function_configuration', side_effect=[config(), changed]):
            with self.assertRaises(suite.IntegrationDenied):
                self.observe()

    def test_timeout_after_invoke_closes_stream_and_denies(self):
        response_stream = self.client.responses[0]['Payload']
        with mock.patch.object(suite.time, 'monotonic', side_effect=[0, 1, 61]):
            with self.assertRaises(suite.IntegrationDenied):
                self.observe()
        self.assertTrue(response_stream.closed)

    def test_target_observer_does_not_retain_sensitive_exception_context(self):
        def fail(*_):
            raise RuntimeError('sensitive-config')
        try:
            lambda_target.observe_stage_target(POLICY, self.client,
                lambda *_: lambda_target.IntegrationResult(True, ('42',)), verify_configuration=fail)
        except lambda_target.TargetDenied as error:
            self.assertIsNone(error.__context__)
            self.assertNotIn('sensitive-config', ''.join(traceback.format_exception(type(error), error, error.__traceback__)))
        else:
            self.fail('configuration verifier failure was accepted')


if __name__ == '__main__':
    unittest.main()
