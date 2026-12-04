import base64
import hashlib
import io
import json
import pathlib
import sys
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'assets' / 'release-protection'))
import fixture_independent_settlement_provider as p

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
META = {'HTTPStatusCode': 200, 'RetryAttempts': 0}
BINDING = {'revision': 4, 'head': 'a' * 64, 'operation_id': 'operation_id_1234', 'generation': 2, 'kind': 'park', 'slot': 'release', 'recovery_role': 'role', 'repository_id': '123'}
APPROVAL = {'version': 1, 'binding': BINDING, 'not_before': '2025-12-31T23:59:00Z', 'expires': '2026-01-01T00:04:00Z', 'effect_verification': 'independent source and observed result', 'sender_drain_verification': 'independent fencing record'}

class S3:
    meta = SimpleNamespace(config=SimpleNamespace(retries={'total_max_attempts': 1}))
    def __init__(self):
        self.approval = APPROVAL.copy()
        self.puts = []
        self.fail = False
    def get_object(self, **kw):
        self.get = kw
        return {'ResponseMetadata': META, 'VersionId': 'approval-v1', 'ObjectLockMode': 'COMPLIANCE', 'ObjectLockRetainUntilDate': NOW + timedelta(days=1), 'Body': io.BytesIO(p.canonical(self.approval))}
    def put_object(self, **kw):
        self.puts.append(kw)
        if self.fail:
            raise TimeoutError()
        return {'ResponseMetadata': META, 'VersionId': 'report-v1', 'ChecksumSHA256': kw['ChecksumSHA256']}

class Tests(unittest.TestCase):
    def setUp(self):
        self.s3 = S3()
        self.provider = p.IndependentSettlementProvider(self.s3, bucket='example-bucket', owner='123456789012', approval_prefix='approvals/', report_prefix='reports/', repository_id='123', recovery_role='role', clock=lambda: NOW, retention_seconds=86400)
        settlement = {k: BINDING[k] for k in ('revision', 'head', 'operation_id', 'generation', 'kind', 'recovery_role')}
        settlement.update(report_digest='0' * 64, inbox={'kind': 'park', 'payload': {}})
        effect = {'reservation': {'origin': 'https://example.com', 'repository_id': 123, 'operation_id': BINDING['operation_id'], 'generation': 2}, 'effect_id': 'a' * 32, 'kind': 'token_mint', 'request_digest': 'b' * 64, 'app': {'app_id': 1, 'installation_id': 2, 'role': 'graph_reader'}, 'mint_effect_id': None, 'target': None}
        revoke = dict(effect, effect_id='c' * 32, kind='token_revoke', mint_effect_id='a' * 32)
        evidence = {'settlement': settlement, 'slot': 'release', 'effects': [{'status': 'effect_observed', 'effect': effect}, {'status': 'effect_observed', 'effect': revoke}], 'inbox': {}}
        raw = p.canonical(evidence)
        self.request = {'version': 1, 'evidence_base64': base64.b64encode(raw).decode(), 'evidence_sha256': hashlib.sha256(raw).hexdigest()}
    def test_confirmed_report_and_binding(self):
        receipt = json.loads(self.provider.verify(self.request))
        self.assertEqual(receipt['evidence_sha256'], self.request['evidence_sha256'])
        self.assertEqual(self.s3.puts[0]['IfNoneMatch'], '*')
        self.assertEqual(self.s3.puts[0]['ObjectLockMode'], 'COMPLIANCE')
        self.assertEqual(self.s3.puts[0]['ChecksumAlgorithm'], 'SHA256')
        self.assertEqual(self.s3.puts[0]['ChecksumSHA256'], base64.b64encode(hashlib.sha256(self.s3.puts[0]['Body']).digest()).decode())
        envelope = json.loads(self.s3.puts[0]['Body'])
        self.assertEqual(hashlib.sha256(p.canonical(envelope['report'])).hexdigest(), receipt['report_sha256'])
        self.assertEqual(self.s3.get['ExpectedBucketOwner'], '123456789012')
    def test_expired_or_wrong_approval_does_not_write(self):
        for change in ({'expires': '2025-12-31T23:59:59Z'}, {'binding': dict(BINDING, head='b' * 64)}, {'sender_drain_verification': ''}, {'expires': '2026-01-01T00:10:00Z'}, {'binding': dict(BINDING, revision=4.0)}):
            self.s3.approval = dict(APPROVAL, **change)
            with self.assertRaises(p.VerificationUnavailable): self.provider.verify(self.request)
        self.assertEqual(self.s3.puts, [])
    def test_malformed_evidence_is_rejected(self):
        original = json.loads(base64.b64decode(self.request['evidence_base64']))
        variants = []
        for change in ('empty', 'scope', 'event', 'missing_revoke'):
            evidence = json.loads(json.dumps(original))
            if change == 'empty': evidence['effects'] = []
            if change == 'scope': evidence['effects'][0]['effect']['reservation']['generation'] = 2.0
            if change == 'event': evidence['settlement']['inbox']['kind'] = 'resolve'
            if change == 'missing_revoke': evidence['effects'].pop()
            variants.append(evidence)
        for evidence in variants:
            raw = p.canonical(evidence)
            request = {'version': 1, 'evidence_base64': base64.b64encode(raw).decode(), 'evidence_sha256': hashlib.sha256(raw).hexdigest()}
            with self.assertRaises(p.VerificationUnavailable): self.provider.verify(request)
        self.assertEqual(self.s3.puts, [])

    def test_post_write_expiry_is_not_receipted(self):
        times = iter((NOW, NOW, NOW + timedelta(minutes=5)))
        self.provider.clock = lambda: next(times)
        with self.assertRaises(p.VerificationUnavailable): self.provider.verify(self.request)
        self.assertEqual(len(self.s3.puts), 1)

    def test_ambiguous_write_is_not_retried(self):
        self.s3.fail = True
        with self.assertRaises(p.VerificationUnavailable): self.provider.verify(self.request)
        self.assertEqual(len(self.s3.puts), 1)

if __name__ == '__main__': unittest.main()
