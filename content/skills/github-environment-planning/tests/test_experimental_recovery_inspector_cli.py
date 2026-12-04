import contextlib
import io
import json
from pathlib import Path
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release-protection'))
import experimental_recovery_inspector_cli as cli
import test_experimental_recovery_inspection as fixture
import test_experimental_aws_client as aws_fixture
import experimental_aws_client as aws


class InspectorTests(fixture.RecoveryInspectionTests):
    def result(self, **overrides):
        options = {'authority_incarnation': self.incarnation, 'witness_revision': len(self.entries),
                   'witness_head': self.head}
        options.update(overrides)
        client = mock.Mock()
        client.history.return_value = self.entries
        result = cli.inspect(client, self.f.parser, self.f.intent, self.f.snapshot, 'applied',
                             self.evidence, self.report, **options)
        client.history.assert_called_once_with()
        return result

    def test_read_only_result_and_unknown_claims(self):
        result = self.result()
        self.assertEqual(result['result'], 'pass')
        self.assertEqual(result['claims']['history_and_signed_bindings'], 'pass')
        self.assertEqual(result['claims']['settlement_authority'], 'not_granted')
        for claim in cli._UNKNOWN:
            self.assertEqual(result['claims'][claim], 'unknown')

    def test_stale_and_mismatched_pins_fail(self):
        for change in ({'witness_revision': 7}, {'witness_head': '0' * 64},
                       {'authority_incarnation': '0' * 64}):
            self.assertEqual(self.result(**change)['result'], 'fail')
        client = mock.Mock()
        client.history.return_value = self.entries
        result = cli.inspect(client, self.f.parser, self.f.intent, '0' * 64, 'applied',
                             self.evidence, self.report, authority_incarnation=self.incarnation,
                             witness_revision=len(self.entries), witness_head=self.head)
        self.assertEqual(result['result'], 'fail')

    def test_cli_sanitizes_missing_input(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = cli.main(['--config', '/missing-secret-path', '--intent', 'x', '--evidence', 'x', '--report', 'x'])
        self.assertEqual(code, 1)
        self.assertNotIn('missing-secret', output.getvalue())
        self.assertEqual(json.loads(output.getvalue())['result'], 'fail')

    def test_cli_success_fetches_only_history(self):
        import experimental_blob_authority as blob
        config = {'region': 'us-east-1', 'account_id': '123456789012', 'api_id': 'abcdefghij',
                  'stage': 'fixture', 'domain': self.f.domain, 'repository_id': self.f.intent.target.repository_id,
                  'authority_incarnation': self.incarnation, 'witness_revision': len(self.entries),
                  'witness_head': self.head, 'snapshot_digest': self.f.snapshot, 'outcome': 'applied',
                  'key_epoch': 'a' * 64, 'public_jwk': {}, 'forbidden_public_keys': [{}]}
        projected = []
        for raw in self.entries:
            item = json.loads(raw)
            projected.append({'record': json.loads(item['record']), 'recovery': item['recovery']})
        transport = aws_fixture.FakeTransport()
        transport.result = (200, aws_fixture.wire({'entries': projected}))
        files = {'config': json.dumps(config).encode(), 'intent': blob._encode(self.f.intent),
                 'evidence': self.evidence, 'report': self.report}
        session = types.ModuleType('botocore.session')
        session.get_session = lambda: mock.Mock(get_credentials=lambda: object())
        botocore = types.ModuleType('botocore')
        botocore.session = session
        output = io.StringIO()
        parser_module = types.SimpleNamespace(**vars(cli.attestation))
        parser_module.RecoveryAttestationParser = lambda *args, **kwargs: self.f.parser
        aws_module = types.SimpleNamespace(**vars(cli.aws))
        aws_module.SigV4Signer = lambda *args: aws_fixture.FakeSigner()
        aws_module.HTTPSOnce = lambda: transport
        with mock.patch.dict(sys.modules, {'botocore': botocore, 'botocore.session': session}), \
             mock.patch.object(cli, '_read', side_effect=lambda path, limit: files[path]), \
             mock.patch.object(cli, 'attestation', parser_module), \
             mock.patch.object(cli, 'aws', aws_module), \
             contextlib.redirect_stdout(output):
            code = cli.main(['--config', 'config', '--intent', 'intent', '--evidence', 'evidence', '--report', 'report'])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output.getvalue())['result'], 'pass')
        self.assertEqual(len(transport.calls), 1)
        self.assertEqual(transport.calls[0][0], 'GET')
        self.assertTrue(transport.calls[0][1].endswith('/v1/history'))


class HistoryClientTests(aws_fixture.JournalApiClientTests):
    def test_history_reconstructs_exact_bytes_and_only_gets(self):
        import experimental_history_authority as history
        import hashlib
        import experimental_blob_authority as blob
        first = history._entry(0, '0' * 64, aws_fixture.GENESIS)
        second = history._entry(1, hashlib.sha256(first).hexdigest(), aws_fixture.INTENT)
        projected = [{'record': json.loads(blob._encode(record)), 'recovery': None}
                     for record in (aws_fixture.GENESIS, aws_fixture.INTENT)]
        self.transport.result = (200, aws_fixture.wire({'entries': projected}))
        self.assertEqual(self.api.history(), (first, second))
        self.assertEqual(self.transport.calls[0][:3], ('GET',
            'https://abcdefghij.execute-api.us-east-1.amazonaws.com/fixture/v1/history', b''))
        for bad in ({'entries': []}, {'entries': projected[::-1]}, {'entries': projected, 'extra': 1}):
            self.transport.result = (200, aws_fixture.wire(bad))
            with self.assertRaises(aws.ClientError):
                self.api.history()


if __name__ == '__main__':
    unittest.main()
