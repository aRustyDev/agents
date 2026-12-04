import copy
import dataclasses
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release-protection'))
import experimental_aws_binding_observer as observer


class Meta:
    def __init__(self, service):
        self.region_name = 'us-east-1'
        self.endpoint_url = f'https://{service}.us-east-1.amazonaws.com'


class FakeSTS:
    def __init__(self):
        self.meta = Meta('sts')
        self.identity = {'Account': '123456789012', 'UserId': 'AROA1234567890123456:fixture',
                         'Arn': 'arn:aws:sts::123456789012:assumed-role/fixture/fixture'}
        self.calls = []

    def get_caller_identity(self):
        self.calls.append('identity')
        return copy.deepcopy(self.identity)


class FakeGateway:
    def __init__(self):
        self.meta = Meta('apigateway')
        self.api = {'id': 'abcdefghij', 'disableExecuteApiEndpoint': True,
                    'endpointConfiguration': {'types': ['REGIONAL']},
                    'policy': '{"Version":"2012-10-17","Statement":[]}'}
        self.stage = {'stageName': 'fixture', 'deploymentId': 'abc123'}
        self.calls = []

    def get_rest_api(self, **kwargs):
        self.calls.append(('api', kwargs))
        return copy.deepcopy(self.api)

    def get_stage(self, **kwargs):
        self.calls.append(('stage', kwargs))
        return copy.deepcopy(self.stage)


class BindingObservationTests(unittest.TestCase):
    def setUp(self):
        self.sts, self.gateway = FakeSTS(), FakeGateway()
        self.config = observer.BindingConfig('123456789012', 'AROA1234567890123456', 'us-east-1',
                                             'abcdefghij', 'fixture', 'abc123', True)

    def observe(self):
        return observer.observe(self.sts, self.gateway, self.config)

    def test_stable_control_plane_is_observed_without_mutating_or_returning_policy(self):
        result = self.observe()
        self.assertEqual(result.api_id, self.config.api_id)
        self.assertEqual(len(result.config_digest), 64)
        self.assertNotIn('Statement', repr(result))
        self.assertEqual(self.sts.calls, ['identity', 'identity'])
        self.assertEqual([x[0] for x in self.gateway.calls], ['api', 'stage', 'api', 'stage'])

    def test_wrong_account_role_session_or_endpoint_fails_closed(self):
        for field, value in [('Account', '999999999999'), ('UserId', 'AROA9999999999999999:fixture'),
                             ('Arn', 'arn:aws:sts::123456789012:assumed-role/fixture/other')]:
            with self.subTest(field=field):
                self.setUp()
                self.sts.identity[field] = value
                with self.assertRaises(observer.BindingObservationError):
                    self.observe()
                self.assertEqual(self.gateway.calls, [])
        self.setUp()
        self.gateway.meta.endpoint_url = 'https://attacker.example'
        with self.assertRaises(observer.BindingObservationError):
            self.observe()
        self.assertEqual(self.sts.calls, [])

    def test_disabled_endpoint_stage_and_deployment_are_exactly_pinned(self):
        for field, value in [('id', 'zzzzzzzzzz'), ('disableExecuteApiEndpoint', False),
                             ('endpointConfiguration', {'types': ['PRIVATE']})]:
            with self.subTest(field=field):
                self.setUp()
                self.gateway.api[field] = value
                with self.assertRaises(observer.BindingObservationError):
                    self.observe()
        for field, value in [('stageName', 'other'), ('deploymentId', 'other'),
                             ('variables', {'function': 'other'}), ('canarySettings', {'percentTraffic': 10})]:
            with self.subTest(field=field):
                self.setUp()
                self.gateway.stage[field] = value
                with self.assertRaises(observer.BindingObservationError):
                    self.observe()

    def test_changed_api_policy_or_session_during_observation_is_rejected(self):
        original = self.gateway.get_rest_api
        def changed(**kwargs):
            result = original(**kwargs)
            self.gateway.api['policy'] = '{"Version":"other"}'
            return result
        self.gateway.get_rest_api = changed
        with self.assertRaises(observer.BindingObservationError):
            self.observe()
        self.setUp()
        original_identity = self.sts.get_caller_identity
        def changed_identity():
            result = original_identity()
            self.sts.identity['UserId'] = 'AROA1234567890123456:other'
            self.sts.identity['Arn'] = 'arn:aws:sts::123456789012:assumed-role/fixture/other'
            return result
        self.sts.get_caller_identity = changed_identity
        with self.assertRaises(observer.BindingObservationError):
            self.observe()

    def test_invalid_duplicate_policy_and_provider_error_are_sanitized(self):
        self.gateway.api['policy'] = '{"x":1,"x":2}'
        with self.assertRaises(observer.BindingObservationError):
            self.observe()
        self.setUp()
        self.gateway.get_rest_api = lambda **kw: (_ for _ in ()).throw(RuntimeError('secret-provider-text'))
        with self.assertRaises(observer.BindingObservationError) as caught:
            self.observe()
        self.assertNotIn('secret-provider-text', str(caught.exception))

    def test_observation_does_not_claim_deployed_methods_or_authorization(self):
        # A stable control-plane view alone says nothing about the methods in
        # the deployment snapshot or the effective permissions of its callers.
        self.assertTrue(self.observe().config_digest)
        self.gateway.stage['canarySettings'] = {'deploymentId': 'different'}
        with self.assertRaises(observer.BindingObservationError):
            self.observe()

    def test_invalid_pinned_configuration_rejected_before_any_aws_call(self):
        self.config = dataclasses.replace(self.config, region='elsewhere')
        with self.assertRaises(observer.BindingObservationError):
            self.observe()
        self.assertEqual(self.sts.calls, [])
        self.assertEqual(self.gateway.calls, [])


if __name__ == '__main__':
    unittest.main()
