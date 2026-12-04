import json
import hashlib
import io
import unittest
import base64
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

import test_shared_fixture_journal as fixture
import experimental_aws_ingress as gateway
import fixture_runtime_aws_bootstrap as bootstrap


class Client:
    fixture_keys = {}
    def __init__(self, name):
        self.name = name
        self.calls = []
        self.meta = SimpleNamespace(config=SimpleNamespace(retries={'total_max_attempts': 1}))
    def describe_table(self, **kwargs): pass
    def get_item(self, **kwargs): pass
    def update_item(self, **kwargs): pass
    def transact_write_items(self, **kwargs): pass
    def invoke(self, **kwargs): pass
    def get_object(self, **kwargs): pass
    def get_secret_value(self, **kwargs):
        self.calls.append(kwargs)
        apps = {a.role: {'app_id': a.app_id, 'private_key_pem': self.fixture_keys[a.role]}
                for a in fixture.APPS}
        return {'ARN': kwargs['SecretId'], 'VersionId': kwargs['VersionId'],
                'SecretString': json.dumps({'apps': apps, 'webhook_secret': 'x' * 32}),
                'ResponseMetadata': {'HTTPStatusCode': 200, 'RetryAttempts': 0}}


class TestBootstrap(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not Path('/usr/bin/openssl').exists():
            raise unittest.SkipTest('OpenSSL required')
        for app in fixture.APPS:
            result = subprocess.run(['/usr/bin/openssl', 'genpkey', '-algorithm', 'RSA', '-pkeyopt',
                                     'rsa_keygen_bits:2048'], check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            Client.fixture_keys[app.role] = result.stdout.decode('ascii')

    def setUp(self):
        recovery = 'AROAABCDEFGHIJKLMNOQ'
        self.manifest = {'region': 'us-east-1', 'runtime_function_arn':
            'arn:aws:lambda:us-east-1:123456789012:function:fixture-runtime',
            'gateway': {'api_id': 'abcdefghij', 'account_id': '123456789012', 'stage': 'fixture'},
            'repository': {'repository_id': 101, 'owner': 'owner', 'name': 'disposable-fixture',
                           'environment': 'release', 'variable': 'OPT_IN'},
            'policy': {'installation_id': fixture.POLICY.installation_id, 'default_branch': 'main',
                       'environment_id': 23, 'workflow_id': 5, 'operation': 'bootstrap'},
            'graph': {'workflow_path': '.github/workflows/test.yml', 'event': 'push', 'audience': 'https://example.invalid',
                      'preflight_job_name': 'preflight', 'reviewed_sha256': ['a' * 64],
                      'expected_job_names': ['preflight', 'release']},
            'apps': [{'app_id': a.app_id, 'installation_id': a.installation_id, 'role': a.role} for a in fixture.APPS],
            'journal': {'table_arn': fixture.ARN, 'table_id': fixture.TABLE_ID, 'incarnation': fixture.INCARNATION},
            'witness': {'table_arn': 'arn:aws:dynamodb:us-east-1:222222222222:table/witness',
                        'table_id': '01234567-89ab-cdef-0123-456789abcdef'},
            'credentials': {'secret_arn': 'arn:aws:secretsmanager:us-east-1:123456789012:secret:fixture-abcdef',
                            'version_id': 'a' * 32},
            'verifier': {'function_arn': 'arn:aws:lambda:us-east-1:222222222222:function:fixture:17'},
            'report': {'bucket': 'fixture-report-store', 'key_prefix': 'fixture/reports/',
                       'owner_account_id': '222222222222', 'region': 'us-east-1', 'min_retention_seconds': 3600},
            'roles': {'readers': [fixture.ROLE, recovery], 'reservers': [fixture.ROLE], 'recovery': [recovery],
                      'operators': [fixture.ROLE], 'intake': fixture.ROLE}, 'forbidden_app_ids': [999]}
        self.clients = {name: Client(name) for name in ('dynamodb', 'lambda', 'secretsmanager', 's3')}
        self.factory_calls = []
    def factory(self, service, region):
        self.factory_calls.append((service, region))
        return self.clients[service]
    def build(self):
        return bootstrap.build_fixture_handler(gateway._json(self.manifest), 'us-east-1',
                                               confirm_retained=lambda *a: True, client_factory=self.factory)

    def test_manifest_strict_and_no_missing_config_calls(self):
        for raw in ('', '{}', json.dumps(self.manifest)):
            with self.assertRaises(bootstrap.BootstrapError):
                bootstrap.build_fixture_handler(raw, 'us-east-1', confirm_retained=lambda *a: True, client_factory=self.factory)
        self.assertEqual(self.factory_calls, [])
        self.assertEqual(bootstrap.lambda_handler({}, None)['statusCode'], 503)
        self.assertEqual(bootstrap.fixture_lambda_handler({}, None)['statusCode'], 503)

    def test_pinned_secret_and_clients_compose(self):
        with patch.object(bootstrap.composition, 'make_handler', return_value='handler') as make:
            self.assertEqual(self.build(), 'handler')
        self.assertEqual(self.clients['secretsmanager'].calls, [
            {'SecretId': self.manifest['credentials']['secret_arn'], 'VersionId': 'a' * 32}])
        self.assertTrue(callable(make.call_args.args[1].settlement_verifier))
        self.assertEqual({r for _, r in self.factory_calls}, {'us-east-1'})

    def test_optional_response_loss_pin_validates_before_provider_setup(self):
        self.manifest['drop_opt_in_response_for_operation'] = None
        with self.assertRaises(bootstrap.BootstrapError):
            self.build()
        self.assertEqual(self.factory_calls, [])
        self.manifest['drop_opt_in_response_for_operation'] = fixture.OPERATION
        with patch.object(bootstrap.composition, 'make_handler', return_value='handler') as make:
            self.assertEqual(self.build(), 'handler')
        self.assertEqual(make.call_args.args[1].drop_opt_in_response_for_operation, fixture.OPERATION)

    def test_real_default_report_reader_uses_aware_utc_clock(self):
        import fixture_s3_retained_report
        with patch.object(bootstrap.composition, 'make_handler', return_value='handler') as make:
            result = bootstrap.build_fixture_handler(gateway._json(self.manifest), 'us-east-1', client_factory=self.factory)
        self.assertEqual(result, 'handler')
        verifier = make.call_args.args[1].settlement_verifier
        reader = verifier._confirm.__self__
        self.assertIsInstance(reader, fixture_s3_retained_report.S3RetainedReportReader)
        now = reader._clock()
        self.assertIsInstance(now, datetime)
        self.assertIsNotNone(now.utcoffset())
        self.assertEqual(now.utcoffset().total_seconds(), 0)
        report = {'outcome': 'independently verified'}
        evidence_digest = hashlib.sha256(b'evidence').hexdigest()
        report_digest = hashlib.sha256(gateway._json(report).encode('ascii')).hexdigest()
        ref = 'fixture/reports/record#v1'
        envelope = gateway._json({'version': 1, 'report': report, 'evidence_sha256': evidence_digest}).encode('ascii')
        self.clients['s3'].get_object = lambda **kwargs: {
            'Body': io.BytesIO(envelope), 'VersionId': 'v1', 'ObjectLockMode': 'COMPLIANCE',
            'ObjectLockRetainUntilDate': datetime.now(timezone.utc) + timedelta(days=1),
            'ResponseMetadata': {'HTTPStatusCode': 200, 'RetryAttempts': 0}}
        receipt = gateway._json({'version': 1, 'result': 'verified', 'evidence_sha256': evidence_digest,
                                 'report_sha256': report_digest, 'report_ref': ref}).encode('ascii')
        self.clients['lambda'].invoke = lambda **kwargs: {
            'StatusCode': 200, 'ExecutedVersion': '17', 'Payload': io.BytesIO(receipt),
            'ResponseMetadata': {'HTTPStatusCode': 200, 'RetryAttempts': 0}}
        self.assertEqual(verifier(b'evidence'), receipt)

    def test_context_arn_checked_before_provider_setup(self):
        env = {'ISSUE868_FIXTURE_MANIFEST': gateway._json(self.manifest), 'AWS_REGION': 'us-east-1'}
        with patch.dict(os.environ, env, clear=True), patch.object(bootstrap, 'client_factory') as factory:
            for arn in (None, 'arn:aws:lambda:us-east-1:123456789012:function:other',
                        'arn:aws:lambda:us-east-1:999999999999:function:fixture-runtime'):
                result = bootstrap.fixture_lambda_handler({}, SimpleNamespace(invoked_function_arn=arn))
                self.assertEqual(result['statusCode'], 503)
            factory.assert_not_called()

    def test_malformed_private_key_rejected_at_startup(self):
        original = Client.fixture_keys[fixture.APPS[0].role]
        try:
            Client.fixture_keys[fixture.APPS[0].role] = '-----BEGIN PRIVATE KEY-----\nYWJj\n-----END PRIVATE KEY-----\n'
            with self.assertRaises(bootstrap.BootstrapError):
                self.build()
        finally:
            Client.fixture_keys[fixture.APPS[0].role] = original

    def test_retries_and_forbidden_apps_fail_closed(self):
        self.manifest['forbidden_app_ids'] = [fixture.APPS[0].app_id]
        with self.assertRaises(bootstrap.BootstrapError):
            self.build()
        self.assertEqual(self.factory_calls, [])
        self.manifest['forbidden_app_ids'] = [999]
        self.clients['dynamodb'].meta.config.retries = {'total_max_attempts': 2}
        with self.assertRaises(bootstrap.BootstrapError):
            self.build()
        self.assertEqual(self.clients['secretsmanager'].calls, [])

    @unittest.skipUnless(Path('/usr/bin/openssl').exists(), 'OpenSSL required')
    def test_app_jwt_signature_with_fixed_openssl(self):
        with tempfile.TemporaryDirectory() as directory:
            key = Path(directory) / 'key.pem'
            public = Path(directory) / 'pub.pem'
            signature = Path(directory) / 'signature'
            subprocess.run(['/usr/bin/openssl', 'genpkey', '-algorithm', 'RSA', '-pkeyopt', 'rsa_keygen_bits:2048',
                            '-out', str(key)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run(['/usr/bin/openssl', 'pkey', '-in', str(key), '-pubout', '-out', str(public)],
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            app = fixture.APPS[0]
            token = bootstrap._app_jwt(app, {app.role: key.read_bytes()})
            first, second, third = token.split('.')
            signature.write_bytes(base64.urlsafe_b64decode(third + '=' * (-len(third) % 4)))
            subprocess.run(['/usr/bin/openssl', 'dgst', '-sha256', '-verify', str(public), '-signature', str(signature)],
                           input=(first + '.' + second).encode(), check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == '__main__':
    unittest.main()
