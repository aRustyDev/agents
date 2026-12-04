"""Adversarial fixture observations, not an AWS authorization simulation."""
import base64
import copy
from dataclasses import replace
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release-protection'))
import experimental_signing_observation as observer


class Meta:
    def __init__(self, endpoint):
        self.endpoint_url = endpoint


class FakeSTS:
    def __init__(self, p):
        self.meta = Meta('https://sts.us-east-1.amazonaws.com')
        self.identity = {'Account': p.account, 'UserId': p.reader_role_id + ':fixture',
                         'Arn': f'arn:aws:sts::{p.account}:assumed-role/reader/fixture'}

    def get_caller_identity(self):
        return copy.deepcopy(self.identity)


class FakeIAM:
    def __init__(self, p):
        self.meta = Meta('https://iam.amazonaws.com')
        self.signer_admin_state = {'status': 'active', 'authorized_signers': ('reviewed',)}
        self.role = {'Arn': p.writer_role_arn, 'RoleId': p.writer_role_id,
                     'AssumeRolePolicyDocument': {'Version': '2012-10-17', 'Statement': [
                         {'Effect': 'Allow', 'Principal': {'Service': 'lambda.amazonaws.com'},
                          'Action': 'sts:AssumeRole'}]}}

    def get_role(self, **kwargs):
        return {'Role': copy.deepcopy(self.role)}


class FakeLambda:
    def __init__(self, p):
        self.meta = Meta('https://lambda.us-east-1.amazonaws.com')
        self.function = {'FunctionArn': p.function_arn, 'Version': '$LATEST', 'Role': p.writer_role_arn,
                         'PackageType': 'Zip', 'CodeSha256': p.code_sha256, 'State': 'Active',
                         'LastUpdateStatus': 'Successful', 'SigningProfileVersionArn': p.profile_version_arn,
                         'SigningJobArn': p.signing_job_arn, 'RevisionId': 'revision-1'}
        self.attachment = {'FunctionName': p.function_arn, 'CodeSigningConfigArn': p.signing_config_arn}
        self.signing = {'CodeSigningConfigArn': p.signing_config_arn, 'LastModified': '2026-01-01T00:00:00.000+0000',
                        'CodeSigningPolicies': {'UntrustedArtifactOnDeployment': 'Enforce'},
                        'AllowedPublishers': {'SigningProfileVersionArns': [p.profile_version_arn]}}

    def get_function_configuration(self, **kwargs):
        return copy.deepcopy(self.function)

    def get_function_code_signing_config(self, **kwargs):
        return copy.deepcopy(self.attachment)

    def get_code_signing_config(self, **kwargs):
        return {'CodeSigningConfig': copy.deepcopy(self.signing)}


class SigningObservationTests(unittest.TestCase):
    def setUp(self):
        account, region = '123456789012', 'us-east-1'
        self.p = observer.SigningPins(account, region, 'AROA' + 'A' * 16,
            f'arn:aws:iam::{account}:role/issue-868-writer', 'AROA' + 'B' * 16,
            f'arn:aws:lambda:{region}:{account}:function:issue-868-writer',
            base64.b64encode(b'a' * 32).decode(),
            f'arn:aws:lambda:{region}:{account}:code-signing-config:csc-' + 'a' * 17,
            f'arn:aws:signer:{region}:{account}:/signing-profiles/fixture/Version123',
            f'arn:aws:signer:{region}:{account}:/signing-jobs/12345678-aaaa')
        self.sts, self.iam, self.client = FakeSTS(self.p), FakeIAM(self.p), FakeLambda(self.p)

    def observe(self):
        return observer.observe(self.sts, self.iam, self.client, self.p)

    def test_matching_fixture_produces_only_a_digest(self):
        result = self.observe()
        self.assertRegex(result, r'^[0-9a-f]{64}$')
        self.assertFalse(hasattr(observer, 'verify'))

    def test_enforce_attachment_does_not_make_existing_unsigned_code_signed(self):
        del self.client.function['SigningProfileVersionArn']
        del self.client.function['SigningJobArn']
        with self.assertRaises(observer.SigningObservationError):
            self.observe()

    def test_wrong_policy_profile_job_or_code_rejected(self):
        updates = [
            ('signing', 'CodeSigningPolicies', {'UntrustedArtifactOnDeployment': 'Warn'}),
            ('signing', 'AllowedPublishers', {'SigningProfileVersionArns': [self.p.profile_version_arn, 'other']}),
            ('attachment', 'CodeSigningConfigArn', 'other'),
            ('function', 'SigningJobArn', 'other'),
            ('function', 'CodeSha256', base64.b64encode(b'b' * 32).decode()),
            ('function', 'Layers', [{'Arn': 'unexpected'}]),
            ('function', 'Environment', {'Variables': {'unexpected': 'secret'}}),
        ]
        for group, key, value in updates:
            with self.subTest(group=group, key=key):
                self.setUp()
                getattr(self.client, group)[key] = value
                with self.assertRaises(observer.SigningObservationError):
                    self.observe()

    def test_role_replacement_and_same_reader_writer_are_rejected(self):
        self.iam.role['RoleId'] = 'AROA' + 'C' * 16
        with self.assertRaises(observer.SigningObservationError):
            self.observe()
        self.setUp()
        self.p = replace(self.p, reader_role_id=self.p.writer_role_id)
        with self.assertRaises(observer.SigningObservationError):
            self.observe()

    def test_changed_revision_between_reads_is_rejected(self):
        original = self.client.get_function_configuration
        def changed(**kwargs):
            value = original(**kwargs)
            self.client.function['RevisionId'] = 'revision-2'
            return value
        self.client.get_function_configuration = changed
        with self.assertRaises(observer.SigningObservationError):
            self.observe()

    def test_attachment_can_change_after_last_read_before_digest_returns(self):
        # The observation is not a lock. A trusted configuration administrator
        # may detach the config after the second attachment read but before the
        # caller receives the digest. All sampled fields still match their pins.
        original = self.client.get_code_signing_config
        calls = []

        def detach_after_read(**kwargs):
            value = original(**kwargs)
            calls.append('signing config read')
            if len(calls) == 2:
                self.client.attachment = {}
            return value

        self.client.get_code_signing_config = detach_after_read
        self.assertRegex(self.observe(), r'^[0-9a-f]{64}$')
        self.assertEqual(len(calls), 2)
        self.assertEqual(self.client.attachment, {})
        with self.assertRaises(observer.SigningObservationError):
            self.observe()

    def test_signer_admin_changes_are_not_part_of_the_observation(self):
        # These separate fixture states stand for policy/custody changes made
        # by an administrator. They are not passed to the observer, which does
        # not inspect signer job permissions or current profile status. A
        # matching digest therefore cannot prove who may sign the next package.
        before = self.observe()
        self.iam.signer_admin_state['authorized_signers'] = ('reviewed', 'unreviewed')
        self.assertEqual(self.observe(), before)
        self.iam.signer_admin_state['status'] = 'revoked'
        self.assertEqual(self.observe(), before)
        self.assertEqual(self.iam.signer_admin_state['status'], 'revoked')

    def test_endpoint_and_provider_errors_fail_closed_without_details(self):
        self.client.meta.endpoint_url = 'https://attacker.invalid'
        with self.assertRaises(observer.SigningObservationError):
            self.observe()
        self.setUp()
        self.client.get_code_signing_config = lambda **kw: (_ for _ in ()).throw(RuntimeError('private-provider-data'))
        with self.assertRaises(observer.SigningObservationError) as caught:
            self.observe()
        self.assertNotIn('private-provider-data', str(caught.exception))


if __name__ == '__main__':
    unittest.main()
