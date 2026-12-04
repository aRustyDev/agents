import base64
import hashlib
import os
import pathlib
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1] / 'assets' / 'release-protection'
sys.path.insert(0, str(ROOT))
import fixture_independent_settlement_lambda as entry
import fixture_independent_settlement_provider as provider

MANIFEST = {'version': 1, 'function_arn': 'arn:aws:lambda:us-east-1:123456789012:function:verify', 'region': 'us-east-1', 'bucket': 'example-bucket', 'owner': '123456789012', 'approval_prefix': 'a/', 'report_prefix': 'r/', 'repository_id': 'repo', 'recovery_role': 'role', 'retention_seconds': 1000}
RAW = provider.canonical(MANIFEST)
ENV = {'SETTLEMENT_PROVIDER_MANIFEST_BASE64': base64.b64encode(RAW).decode(), 'SETTLEMENT_PROVIDER_MANIFEST_SHA256': hashlib.sha256(RAW).hexdigest(), 'AWS_REGION': 'us-east-1', 'AWS_LAMBDA_FUNCTION_VERSION': '3'}
CONTEXT = types.SimpleNamespace(invoked_function_arn=MANIFEST['function_arn'] + ':3')

class Tests(unittest.TestCase):
    def test_default_denies(self):
        with self.assertRaises(RuntimeError): entry.handler({}, CONTEXT)

    def test_enabled_returns_exact_encoded_receipt(self):
        calls = []
        boto = types.ModuleType('boto3')
        boto.client = lambda *a, **k: calls.append((a, k)) or object()
        botocore = types.ModuleType('botocore')
        config = types.ModuleType('botocore.config')
        config.Config = lambda **kwargs: kwargs
        receipt = b'{"result":"verified"}'
        class FakeProvider:
            def __init__(self, client, **kwargs): self.kwargs = kwargs
            def verify(self, event): return receipt
        with patch.dict(os.environ, ENV, clear=True), patch.dict(sys.modules, {'boto3': boto, 'botocore': botocore, 'botocore.config': config}), patch.object(provider, 'IndependentSettlementProvider', FakeProvider):
            self.assertEqual(base64.b64decode(entry.enabled_handler({}, CONTEXT)), receipt)
        self.assertEqual(calls[0][1]['config']['retries']['total_max_attempts'], 1)

    def test_manifest_and_context_fail_closed(self):
        for env, context in ((dict(ENV, SETTLEMENT_PROVIDER_MANIFEST_SHA256='0' * 64), CONTEXT), ({k: v for k, v in ENV.items() if k != 'AWS_LAMBDA_FUNCTION_VERSION'}, CONTEXT), (dict(ENV, AWS_LAMBDA_FUNCTION_VERSION='$LATEST'), CONTEXT), (ENV, types.SimpleNamespace(invoked_function_arn=MANIFEST['function_arn'] + ':alias')), (ENV, types.SimpleNamespace(invoked_function_arn=MANIFEST['function_arn'])), (ENV, types.SimpleNamespace(invoked_function_arn=MANIFEST['function_arn'] + ':4'))):
            with patch.dict(os.environ, env, clear=True), self.assertRaisesRegex(RuntimeError, 'unavailable'):
                entry.enabled_handler({}, context)

    def test_reproducible_package_import(self):
        builder = ROOT / 'infrastructure' / 'build_independent_settlement_package.py'
        with tempfile.TemporaryDirectory() as directory:
            first, second = pathlib.Path(directory) / 'a.zip', pathlib.Path(directory) / 'b.zip'
            for dest in (first, second): subprocess.run([sys.executable, str(builder), str(dest)], check=True)
            self.assertEqual(first.read_bytes(), second.read_bytes())
            subprocess.run([sys.executable, '-c', 'import fixture_independent_settlement_lambda, fixture_independent_settlement_provider'], cwd=directory, env=dict(os.environ, PYTHONPATH=str(first)), check=True)

if __name__ == '__main__': unittest.main()
