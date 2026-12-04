import base64
import copy
from dataclasses import asdict
import hashlib
from pathlib import Path
import sys
import traceback
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release'))
import lambda_target as target

ARN = 'arn:aws:lambda:us-east-1:123456789012:function:stage-fixture'
ALIAS = 'stage'
VERSION = '3'
DIGEST = hashlib.sha256(b'synthetic inner ZIP').hexdigest()
CODE_SHA = base64.b64encode(bytes.fromhex(DIGEST)).decode('ascii')
POLICY = target.TargetPolicy(ARN, ALIAS, VERSION, DIGEST)


class FakeLambda:
    def __init__(self):
        self.aliases = [dict(AliasArn=ARN + ':' + ALIAS, Name=ALIAS,
                             FunctionVersion=VERSION, RevisionId='revision-1',
                             RoutingConfig={'AdditionalVersionWeights': {}})]
        self.configs = [dict(FunctionArn=ARN + ':' + VERSION, Version=VERSION,
                             CodeSha256=CODE_SHA, PackageType='Zip', State='Active',
                             LastUpdateStatus='Successful', RevisionId='config-revision-1',
                             Runtime='python3.12', Handler='index.handler',
                             Role='arn:aws:iam::123456789012:role/fixture-runtime',
                             Layers=[], Environment={'Variables': {}},
                             VpcConfig={'SubnetIds': [], 'SecurityGroupIds': []},
                             RuntimeVersionConfig={'RuntimeVersionArn': 'arn:aws:lambda:us-east-1::runtime:fixture'})]
        self.calls = []

    def get_alias(self, **kwargs):
        self.calls.append(('alias', kwargs))
        value = self.aliases.pop(0) if len(self.aliases) > 1 else self.aliases[0]
        if isinstance(value, Exception):
            raise value
        return copy.deepcopy(value)

    def get_function_configuration(self, **kwargs):
        self.calls.append(('configuration', kwargs))
        value = self.configs.pop(0) if len(self.configs) > 1 else self.configs[0]
        if isinstance(value, Exception):
            raise value
        return copy.deepcopy(value)


class LambdaObservationTests(unittest.TestCase):
    def setUp(self):
        self.client = FakeLambda()
        self.suite_calls = []
        self.configuration_calls = []

    def suite(self, alias_arn, version):
        self.suite_calls.append((alias_arn, version))
        return target.IntegrationResult(True, (VERSION, VERSION))

    def verify_configuration(self, policy, cfg):
        self.configuration_calls.append((policy, cfg))
        stable = {key: value for key, value in cfg.items() if key != 'ResponseMetadata'}
        return policy == POLICY and stable == FakeLambda().configs[0]

    def observe(self, policy=POLICY, integration=None, verifier=None):
        return target.observe_stage_target(policy, self.client, integration or self.suite,
                                           verify_configuration=verifier or self.verify_configuration)

    def test_exact_alias_and_immutable_version_with_inner_zip_digest(self):
        observation = self.observe()
        self.assertEqual(observation, target.TargetObservation(
            ARN, ARN + ':' + ALIAS, 'revision-1', VERSION, DIGEST, 2,
            'config-revision-1', 'arn:aws:lambda:us-east-1::runtime:fixture'))
        self.assertEqual(self.suite_calls, [(ARN + ':' + ALIAS, VERSION)])
        self.assertEqual(len(self.configuration_calls), 2)
        self.assertEqual(self.client.calls, [
            ('alias', {'FunctionName': ARN, 'Name': ALIAS}),
            ('configuration', {'FunctionName': ARN, 'Qualifier': VERSION}),
            ('alias', {'FunctionName': ARN, 'Name': ALIAS}),
            ('configuration', {'FunctionName': ARN, 'Qualifier': VERSION}),
        ])

    def test_invalid_host_policy_rejected_before_aws_calls(self):
        cases = [
            target.TargetPolicy(ARN + ':3', ALIAS, VERSION, DIGEST),
            target.TargetPolicy('stage-fixture', ALIAS, VERSION, DIGEST),
            target.TargetPolicy(ARN, '$LATEST', VERSION, DIGEST),
            target.TargetPolicy(ARN, '123', VERSION, DIGEST),
            target.TargetPolicy(ARN, ALIAS, '$LATEST', DIGEST),
            target.TargetPolicy(ARN, ALIAS, '03', DIGEST),
            target.TargetPolicy(ARN, ALIAS, VERSION, DIGEST.upper()),
        ]
        for policy in cases:
            with self.subTest(policy=policy), self.assertRaises(target.TargetDenied):
                self.observe(policy)
        self.assertEqual(self.client.calls, [])
        self.assertEqual(self.suite_calls, [])

    def test_alias_mismatch_or_weighted_route_denies_before_suite(self):
        for field, bad in [
            ('AliasArn', ARN + ':other'), ('Name', 'other'),
            ('FunctionVersion', '$LATEST'), ('FunctionVersion', '4'),
            ('RevisionId', None), ('RoutingConfig', None),
            ('RoutingConfig', {'AdditionalVersionWeights': {'4': 0.1}}),
            ('RoutingConfig', {'AdditionalVersionWeights': []}),
            ('RoutingConfig', {'Unknown': {}}),
        ]:
            with self.subTest(field=field, bad=bad):
                self.client = FakeLambda()
                self.client.aliases[0][field] = bad
                with self.assertRaises(target.TargetDenied):
                    self.observe()
                self.assertEqual(self.suite_calls, [])

    def test_wrong_code_digest_or_configuration_denies_before_suite(self):
        for field, bad in [
            ('FunctionArn', ARN + ':4'), ('Version', '4'),
            ('State', 'Pending'), ('LastUpdateStatus', 'InProgress'), ('PackageType', 'Image'),
            ('RevisionId', None), ('Runtime', None), ('Handler', None), ('Role', None),
            ('CodeSha256', base64.b64encode(b'x' * 32).decode()),
            ('CodeSha256', CODE_SHA.rstrip('=')), ('CodeSha256', None),
        ]:
            with self.subTest(field=field, bad=bad):
                self.client = FakeLambda()
                self.client.configs[0][field] = bad
                with self.assertRaises(target.TargetDenied):
                    self.observe()
                self.assertEqual(self.suite_calls, [])

    def test_unapproved_execution_configuration_denied_before_suite(self):
        for field, bad in [
            ('Layers', [{'Arn': 'arn:aws:lambda:us-east-1:123456789012:layer:unexpected:1'}]),
            ('Environment', {'Variables': {'AWS_LAMBDA_EXEC_WRAPPER': '/opt/unexpected'}}),
            ('Role', 'arn:aws:iam::123456789012:role/unreviewed'),
            ('Runtime', 'python3.13'), ('Handler', 'other.handler'),
            ('VpcConfig', {'SubnetIds': ['unapproved'], 'SecurityGroupIds': []}),
            ('FileSystemConfigs', [{'Arn': 'unreviewed', 'LocalMountPath': '/mnt/x'}]),
            ('Architectures', ['arm64']),
        ]:
            with self.subTest(field=field):
                self.client = FakeLambda()
                self.client.configs[0][field] = bad
                with self.assertRaises(target.TargetDenied):
                    self.observe()
                self.assertEqual(self.suite_calls, [])

    def test_missing_or_uncertain_configuration_verifier_denies(self):
        with self.assertRaises(target.TargetDenied):
            target.observe_stage_target(POLICY, self.client, self.suite)
        self.assertEqual(self.client.calls, [])
        for verifier in (lambda *_: False, lambda *_: 1,
                         lambda *_: (_ for _ in ()).throw(OSError('unavailable'))):
            with self.subTest(verifier=verifier):
                self.client = FakeLambda()
                with self.assertRaises(target.TargetDenied):
                    self.observe(verifier=verifier)
                self.assertEqual(self.suite_calls, [])

    def test_configuration_callback_error_does_not_expose_secret_in_traceback(self):
        def fail(_policy, _config):
            raise ValueError('fake-environment-secret')
        try:
            self.observe(verifier=fail)
        except target.TargetDenied as error:
            output = ''.join(traceback.format_exception(type(error), error, error.__traceback__))
            self.assertNotIn('fake-environment-secret', output)
        else:
            self.fail('Callback error must deny the observation')

    def test_failure_traceback_drops_private_comparison_state(self):
        for fail_after_both_reads in (False, True):
            with self.subTest(fail_after_both_reads=fail_after_both_reads):
                self.client = FakeLambda()
                self.client.configs[0]['Environment']['Variables']['DUMMY_SECRET'] = 'synthetic-secret'
                if fail_after_both_reads:
                    changed = copy.deepcopy(self.client.configs[0])
                    changed['Environment']['Variables']['DUMMY_SECRET'] = 'changed-synthetic-secret'
                    self.client.configs.append(changed)
                    integration = self.suite
                else:
                    def integration(*_):
                        raise ValueError('synthetic-callback-error')
                try:
                    self.observe(integration=integration, verifier=lambda *_: True)
                except target.TargetDenied as error:
                    self.assertIsNone(error.__context__)
                    tb = error.__traceback__
                    while tb and tb.tb_frame.f_code.co_name != 'observe_stage_target':
                        tb = tb.tb_next
                    self.assertIsNotNone(tb)
                    for name in ('before', 'after', 'result'):
                        self.assertIsNone(tb.tb_frame.f_locals.get(name))
                else:
                    self.fail('Failure must deny the observation')

    def test_complete_configuration_drift_denied_even_if_verifier_returns_true(self):
        after = copy.deepcopy(self.client.configs[0])
        after['Environment']['Variables']['AWS_LAMBDA_EXEC_WRAPPER'] = '/opt/changed'
        self.client.configs.append(after)
        with self.assertRaises(target.TargetDenied):
            self.observe(verifier=lambda *_: True)

    def test_transport_metadata_can_change_but_raw_configuration_is_not_returned(self):
        first = self.client.configs[0]
        first['Environment']['Variables']['DUMMY_SECRET'] = 'not-a-real-secret'
        first['ResponseMetadata'] = {'RequestId': 'first'}
        after = copy.deepcopy(first)
        after['ResponseMetadata'] = {'RequestId': 'second'}
        self.client.configs.append(after)
        observation = self.observe(verifier=lambda _policy, cfg: cfg['Environment']['Variables'] == {
            'DUMMY_SECRET': 'not-a-real-secret'})
        self.assertNotIn('not-a-real-secret', repr(asdict(observation)))
        self.assertNotIn('Environment', asdict(observation))

    def test_configuration_size_and_unsupported_values_fail_closed(self):
        for field in ({'Environment': {'Variables': {'TOO_LARGE': 'x' * 262145}}},
                      {'Environment': {'Variables': {'BAD': object()}}},
                      {'RuntimeVersionConfig': {'RuntimeVersionArn': None}}):
            with self.subTest(field=list(field)):
                self.client = FakeLambda()
                self.client.configs[0].update(field)
                with self.assertRaises(target.TargetDenied):
                    self.observe(verifier=lambda *_: True)
                self.assertEqual(self.suite_calls, [])

    def test_integration_result_must_prove_every_invocation_used_pinned_version(self):
        cases = [None, True, target.IntegrationResult(False, (VERSION,)),
                 target.IntegrationResult(1, (VERSION,)), target.IntegrationResult(True, ()),
                 target.IntegrationResult(True, ('4',)),
                 target.IntegrationResult(True, (VERSION, '4')),
                 target.IntegrationResult(True, [VERSION])]
        for result in cases:
            with self.subTest(result=result):
                self.client = FakeLambda()
                with self.assertRaises(target.TargetDenied):
                    self.observe(integration=lambda *_: result)
                self.assertEqual(len(self.client.calls), 2)

    def test_alias_or_code_drift_after_suite_denies(self):
        for kind in ('alias-revision', 'alias-version', 'weighted-route', 'code', 'status'):
            with self.subTest(kind=kind):
                self.client = FakeLambda()
                after_alias = copy.deepcopy(self.client.aliases[0])
                after_config = copy.deepcopy(self.client.configs[0])
                if kind == 'alias-revision':
                    after_alias['RevisionId'] = 'revision-2'
                elif kind == 'alias-version':
                    after_alias['FunctionVersion'] = '4'
                elif kind == 'weighted-route':
                    after_alias['RoutingConfig'] = {'AdditionalVersionWeights': {'4': 0.1}}
                elif kind == 'code':
                    after_config['CodeSha256'] = base64.b64encode(b'x' * 32).decode()
                else:
                    after_config['State'] = 'Inactive'
                self.client.aliases.append(after_alias)
                self.client.configs.append(after_config)
                with self.assertRaises(target.TargetDenied):
                    self.observe()

    def test_unavailable_aws_or_integration_fails_closed(self):
        self.client.aliases[0] = OSError('network')
        with self.assertRaises(target.TargetDenied):
            self.observe()
        self.client = FakeLambda()
        with self.assertRaises(target.TargetDenied):
            self.observe(integration=lambda *_: (_ for _ in ()).throw(OSError('runner failed')))
        self.client = FakeLambda()
        self.client.configs = [self.client.configs[0], OSError('readback failed')]
        with self.assertRaises(target.TargetDenied):
            self.observe()


if __name__ == '__main__':
    unittest.main()
