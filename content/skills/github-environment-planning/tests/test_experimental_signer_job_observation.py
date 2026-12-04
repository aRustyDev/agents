"""Offline signer metadata checks; no IAM or cryptographic verification."""
import copy
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release-protection'))
import experimental_signer_job_observation as observer


class Meta:
    def __init__(self, endpoint): self.endpoint_url = endpoint


class FakeSTS:
    def __init__(self, pins):
        self.meta = Meta('https://sts.us-east-1.amazonaws.com')
        self.identity = {'Account': pins.account, 'UserId': pins.reader_role_id + ':fixture',
                         'Arn': f'arn:aws:sts::{pins.account}:assumed-role/reader/fixture'}
    def get_caller_identity(self): return copy.deepcopy(self.identity)


class FakeSigner:
    def __init__(self, p, expires):
        self.meta = Meta('https://signer.us-east-1.amazonaws.com')
        self.fixture_permissions = {'authorized': ['reviewed']}
        self.calls = []
        self.profile = {'profileName': 'issue_868_fixture', 'profileVersion': 'Version123',
                        'profileVersionArn': p.profile_version_arn, 'platformId': 'AWSLambda-SHA384-ECDSA',
                        'status': 'Active'}
        self.job = {'jobId': p.job_id, 'jobOwner': p.account, 'profileName': 'issue_868_fixture',
                    'profileVersion': 'Version123', 'platformId': 'AWSLambda-SHA384-ECDSA',
                    'status': 'Succeeded', 'requestedBy': p.requested_by, 'signatureExpiresAt': expires}
    def get_signing_profile(self, **kwargs):
        self.calls.append(('profile', kwargs))
        return copy.deepcopy(self.profile)
    def describe_signing_job(self, **kwargs):
        self.calls.append(('job', kwargs))
        return copy.deepcopy(self.job)


class SignerJobObservationTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.p = observer.SignerPins('123456789012', 'us-east-1', 'AROA' + 'A' * 16,
            'arn:aws:signer:us-east-1:123456789012:/signing-profiles/issue_868_fixture/Version123',
            'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa',
            'arn:aws:sts::123456789012:assumed-role/issue-868-signer/fixture')
        self.sts = FakeSTS(self.p)
        self.signer = FakeSigner(self.p, self.now + timedelta(hours=1))

    def observe(self):
        return observer.observe(self.sts, self.signer, self.p, clock=lambda: self.now)

    def test_matching_metadata_yields_only_a_digest(self):
        self.assertRegex(self.observe(), r'^[0-9a-f]{64}$')
        self.assertFalse(hasattr(observer, 'verify'))
        expected = [('profile', {'profileName': 'issue_868_fixture', 'profileOwner': self.p.account}),
                    ('job', {'jobId': self.p.job_id})]
        self.assertEqual(self.signer.calls, expected * 2)

    def test_prepared_live_fixture_profile_name_is_accepted(self):
        name = 'issue868_real_fixture_' + 'a' * 16
        self.p = replace(self.p, profile_version_arn=(
            f'arn:aws:signer:{self.p.region}:{self.p.account}:/signing-profiles/{name}/Version123'))
        self.signer.profile.update(profileName=name, profileVersionArn=self.p.profile_version_arn)
        self.signer.job['profileName'] = name
        self.assertRegex(self.observe(), r'^[0-9a-f]{64}$')
        self.p = replace(self.p, profile_version_arn=self.p.profile_version_arn.replace('a' * 16, 'notfixture'))
        with self.assertRaises(observer.SignerObservationError): self.observe()

    def test_revoked_canceled_and_mismatched_metadata_fail_closed(self):
        cases = [('profile', 'status', 'Revoked'), ('profile', 'status', 'Canceled'),
                 ('profile', 'revocationRecord', {'revokedBy': 'fixture'}),
                 ('profile', 'profileVersion', 'Version124'), ('profile', 'platformId', 'other'),
                 ('job', 'status', 'Failed'), ('job', 'revocationRecord', {'revokedBy': 'fixture'}),
                 ('job', 'profileVersion', 'Version124'), ('job', 'jobOwner', '111111111111'),
                 ('job', 'requestedBy', 'arn:aws:iam::123456789012:role/issue-868-other')]
        for group, key, value in cases:
            with self.subTest(group=group, key=key):
                self.setUp()
                getattr(self.signer, group)[key] = value
                with self.assertRaises(observer.SignerObservationError): self.observe()

    def test_expired_or_naive_expiration_and_wrong_identity_fail(self):
        for expiration in (self.now, self.now - timedelta(seconds=1), self.now.replace(tzinfo=None)):
            with self.subTest(expiration=expiration):
                self.signer.job['signatureExpiresAt'] = expiration
                with self.assertRaises(observer.SignerObservationError): self.observe()
        self.setUp()
        self.sts.identity['UserId'] = 'AROA' + 'B' * 16 + ':fixture'
        with self.assertRaises(observer.SignerObservationError): self.observe()

    def test_profile_change_between_reads_rejected(self):
        original = self.signer.get_signing_profile
        def changed(**kwargs):
            value = original(**kwargs)
            self.signer.profile['status'] = 'Revoked'
            return value
        self.signer.get_signing_profile = changed
        with self.assertRaises(observer.SignerObservationError): self.observe()

    def test_endpoint_pin_and_foreign_requester_rejected(self):
        self.signer.meta.endpoint_url = 'https://invalid.example'
        with self.assertRaises(observer.SignerObservationError): self.observe()
        self.setUp()
        self.p = replace(self.p, requested_by='arn:aws:iam::111111111111:role/issue-868-other')
        with self.assertRaises(observer.SignerObservationError): self.observe()

    def test_matching_metadata_does_not_prove_current_signer_authority(self):
        # Effective policies and signer custody are outside these APIs. Both
        # observations can match after an admin grants an attacker permission.
        before = self.observe()
        self.signer.fixture_permissions['authorized'].append('unreviewed')
        self.assertEqual(self.observe(), before)
        self.assertIn('unreviewed', self.signer.fixture_permissions['authorized'])


if __name__ == '__main__': unittest.main()
