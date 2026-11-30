"""Synthetic event correlation; neither input nor its pins are authenticated."""
import base64
import copy
from dataclasses import replace
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets' / 'release-protection'))
import experimental_lambda_update_event_observation as observation


class UpdateEventObservationTests(unittest.TestCase):
    def setUp(self):
        self.p = observation.UpdateEventPins(
            account='123456789012', fixture_token='0123456789abcdef',
            deployer_role_id='AROA' + 'A' * 16, job_id='aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa',
            profile_version='Abcdef1234', object_version='object-version-1',
            code_sha256=base64.b64encode(b'\0' * 32).decode(),
            event_id='bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb',
            request_id='cccccccc-cccc-4ccc-8ccc-cccccccccccc', event_time='2026-11-30T19:14:23Z',
            input_revision='dddddddd-dddd-4ddd-8ddd-dddddddddddd',
            output_revision='eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee')
        p = self.p
        name = 'issue-868-real-signer-' + p.fixture_token
        self.event = {
            'eventSource': 'lambda.amazonaws.com', 'eventName': 'UpdateFunctionCode20150331v2',
            'eventType': 'AwsApiCall', 'awsRegion': 'us-east-1', 'readOnly': False,
            'managementEvent': True, 'recipientAccountId': p.account, 'eventID': p.event_id,
            'requestID': p.request_id, 'eventTime': p.event_time,
            'userIdentity': {'type': 'AssumedRole', 'accountId': p.account,
                'arn': f'arn:aws:sts::{p.account}:assumed-role/{name}-deployer/synthetic-deployer',
                'principalId': p.deployer_role_id + ':synthetic-deployer'},
            'requestParameters': {'functionName': name, 's3Bucket': name + '-' + p.account,
                's3Key': 'signed/' + p.job_id + '.zip', 's3ObjectVersion': p.object_version,
                'revisionId': p.input_revision, 'dryRun': False, 'publish': False},
            'responseElements': {'functionArn': f'arn:aws:lambda:us-east-1:{p.account}:function:{name}',
                'codeSha256': p.code_sha256,
                'signingJobArn': f'arn:aws:signer:us-east-1:{p.account}:/signing-jobs/{p.job_id}',
                'signingProfileVersionArn': (f'arn:aws:signer:us-east-1:{p.account}:/signing-profiles/'
                    f'issue868_real_fixture_{p.fixture_token}/{p.profile_version}'),
                'revisionId': p.output_revision, 'lastUpdateStatus': 'InProgress'},
        }

    def test_captured_shape_matches_only_fixture_observation(self):
        self.assertRegex(observation.observe_event(self.event, self.p), r'^[0-9a-f]{64}$')
        self.assertFalse(hasattr(observation, 'verify'))
        # The event reports an update accepted for processing. There is no
        # attested completion or attachment of Enforce in this API response.
        self.assertEqual(self.event['responseElements']['lastUpdateStatus'], 'InProgress')
        self.assertNotIn('codeSigningConfigArn', self.event['responseElements'])

    def test_inconsistent_s3_or_provider_response_is_rejected(self):
        fields = [('requestParameters', 's3Bucket', 'other'),
                  ('requestParameters', 's3Key', 'signed/other.zip'),
                  ('requestParameters', 's3ObjectVersion', 'different-version'),
                  ('requestParameters', 'revisionId', 'other'),
                  ('requestParameters', 'dryRun', True),
                  ('responseElements', 'codeSha256', base64.b64encode(b'X' * 32).decode()),
                  ('responseElements', 'signingJobArn', 'other'),
                  ('responseElements', 'signingProfileVersionArn', 'other'),
                  ('responseElements', 'lastUpdateStatus', 'Successful')]
        for section, name, value in fields:
            with self.subTest(field=name):
                event = copy.deepcopy(self.event)
                event[section][name] = value
                with self.assertRaises(observation.EventObservationError):
                    observation.observe_event(event, self.p)

    def test_wrong_identity_error_or_other_event_is_rejected(self):
        events = []
        for section, key, value in [('userIdentity', 'principalId', 'AROA' + 'Z' * 16 + ':synthetic-deployer'),
                                    ('userIdentity', 'arn', 'arn:aws:sts::123456789012:assumed-role/other/session')]:
            event = copy.deepcopy(self.event)
            event[section][key] = value
            events.append(event)
        for key, value in [('eventSource', 's3.amazonaws.com'), ('eventName', 'CreateFunction20150331'),
                           ('errorCode', 'AccessDenied'), ('recipientAccountId', '999999999999'),
                           ('eventID', 'ffffffff-ffff-4fff-8fff-ffffffffffff')]:
            event = copy.deepcopy(self.event)
            event[key] = value
            events.append(event)
        for event in events:
            with self.subTest(event=event), self.assertRaises(observation.EventObservationError):
                observation.observe_event(event, self.p)

    def test_invalid_pins_and_malformed_event_fail_closed(self):
        for pins in (replace(self.p, object_version=''), replace(self.p, object_version='null'),
                     replace(self.p, object_version='null\n'),
                     replace(self.p, account='123'), replace(self.p, account='١٢٣٤٥٦٧٨٩٠١٢'),
                     replace(self.p, code_sha256='not-base64'), replace(self.p, event_time='yesterday'),
                     replace(self.p, event_time='2026-1-1T1:2:3Z')):
            with self.subTest(pins=pins), self.assertRaises(observation.EventObservationError):
                observation.observe_event(self.event, pins)
        for event in (None, {}, {'userIdentity': []}):
            with self.subTest(event=event), self.assertRaises(observation.EventObservationError):
                observation.observe_event(event, self.p)

    def test_account_and_timestamp_pins_are_canonical(self):
        for pins in (replace(self.p, account='١٢٣٤٥٦٧٨٩٠١٢'),
                     replace(self.p, event_time='2026-1-1T1:2:3Z')):
            with self.subTest(pins=pins), self.assertRaises(ValueError):
                observation._validate(pins)

    def test_supplied_input_is_replayable_and_can_be_forged(self):
        # No signed log or protected pin is verified. A consistent fabricated
        # event and changed caller pin are indistinguishable to this observer.
        first = observation.observe_event(self.event, self.p)
        self.assertEqual(first, observation.observe_event(copy.deepcopy(self.event), self.p))
        fake = copy.deepcopy(self.event)
        fake['requestParameters']['s3ObjectVersion'] = 'reuploaded-version'
        second = observation.observe_event(fake, replace(self.p, object_version='reuploaded-version'))
        self.assertNotEqual(first, second)


if __name__ == '__main__':
    unittest.main()
