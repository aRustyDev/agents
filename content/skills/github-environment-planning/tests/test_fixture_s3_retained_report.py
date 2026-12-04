from datetime import datetime, timedelta, timezone
import hashlib
import io
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release-protection'))
import fixture_s3_retained_report as module

NOW = datetime(2030, 1, 1, tzinfo=timezone.utc)
EVIDENCE = 'a' * 64
REPORT = {'outcome': 'verified'}
DIGEST = hashlib.sha256(module._canonical(REPORT)).hexdigest()
RECEIPT = module._canonical({'version': 1, 'result': 'verified', 'evidence_sha256': EVIDENCE,
                             'report_sha256': DIGEST, 'report_ref': 'reports/example#v1'})


class Client:
    def __init__(self):
        self.meta = SimpleNamespace(config=SimpleNamespace(retries={'total_max_attempts': 1}))
        self.calls = []
        self.mutate = lambda r: None

    def get_object(self, **kwargs):
        self.calls.append(kwargs)
        envelope = {'version': 1, 'report': REPORT, 'evidence_sha256': EVIDENCE}
        result = {'Body': io.BytesIO(module._canonical(envelope)), 'VersionId': 'v1',
                  'ObjectLockMode': 'COMPLIANCE', 'ObjectLockRetainUntilDate': NOW + timedelta(days=2),
                  'ResponseMetadata': {'HTTPStatusCode': 200, 'RetryAttempts': 0}}
        self.mutate(result)
        return result


class RetainedReportTests(unittest.TestCase):
    def setUp(self):
        self.client = Client()
        self.reader = module.S3RetainedReportReader(self.client, bucket='fixture-bucket', key_prefix='reports/',
            owner_account_id='222222222222', runtime_account_id='111111111111', clock=lambda: NOW,
            min_retention_seconds=3600)

    def confirm(self, ref='reports/example#v1', digest=DIGEST, evidence=EVIDENCE, receipt=RECEIPT):
        return self.reader.confirm_retained(ref, digest, evidence, receipt)

    def test_pinned_read(self):
        self.assertIs(self.confirm(), True)
        self.assertEqual(self.client.calls, [{'Bucket': 'fixture-bucket', 'Key': 'reports/example',
            'VersionId': 'v1', 'ExpectedBucketOwner': '222222222222'}])

    def test_bad_inputs_do_not_read(self):
        for ref in ('other/x#v1', 'reports/#v1', 'reports/x#null', 'reports/x', 'reports/x#v1#v2'):
            with self.subTest(ref=ref), self.assertRaises(module.RetainedReportError):
                self.confirm(ref=ref)
        self.assertEqual(self.client.calls, [])

    def test_unconfirmed_response_fails(self):
        changes = [lambda r: r.update(VersionId='v2'), lambda r: r.update(ObjectLockMode='GOVERNANCE'),
            lambda r: r.pop('ObjectLockRetainUntilDate'),
            lambda r: r.update(ObjectLockRetainUntilDate=NOW + timedelta(seconds=3600)),
            lambda r: r['ResponseMetadata'].update(RetryAttempts=1),
            lambda r: r.update(Body=io.BytesIO(b'{"version":1,"version":1}')),
            lambda r: r.update(Body=io.BytesIO(b'x' * (1024 * 1024 + 1)))]
        for change in changes:
            self.client.mutate = change
            with self.subTest(change=change), self.assertRaises(module.RetainedReportError):
                self.confirm()

    def test_binding_and_retry_configuration(self):
        for kwargs in ({'digest': 'b' * 64}, {'evidence': 'b' * 64}, {'receipt': b'other'}):
            with self.subTest(kwargs=kwargs), self.assertRaises(module.RetainedReportError):
                self.confirm(**kwargs)
        self.client.meta.config.retries = {'total_max_attempts': 2}
        with self.assertRaises(module.RetainedReportError):
            self.confirm()

    def test_retention_is_checked_again_after_the_stream_is_closed(self):
        for offset in (2, -1):
            with self.subTest(offset=offset):
                def set_deadline(response):
                    body.append(response['Body'])
                    response['ObjectLockRetainUntilDate'] = NOW + timedelta(seconds=3601)

                def clock():
                    if not body:
                        return NOW
                    self.assertTrue(body[0].closed)
                    clock_checks.append(True)
                    return NOW + timedelta(seconds=offset)

                body, clock_checks = [], []
                self.client.mutate = set_deadline
                reader = module.S3RetainedReportReader(self.client, bucket='fixture-bucket', key_prefix='reports/',
                    owner_account_id='222222222222', runtime_account_id='111111111111', clock=clock,
                    min_retention_seconds=3600)
                with self.assertRaises(module.RetainedReportError):
                    reader.confirm_retained('reports/example#v1', DIGEST, EVIDENCE, RECEIPT)
                self.assertEqual(clock_checks, [True])

    def test_uncertain_failure_has_no_retry(self):
        def fail(**kwargs):
            self.client.calls.append(kwargs)
            raise TimeoutError()
        self.client.get_object = fail
        with self.assertRaises(module.RetainedReportError):
            self.confirm()
        self.assertEqual(len(self.client.calls), 1)


if __name__ == '__main__':
    unittest.main()
