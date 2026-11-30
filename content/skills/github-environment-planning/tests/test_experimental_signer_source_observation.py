"""Synthetic Signer source bindings, not signature or custody verification."""
from dataclasses import replace
import hashlib
import io
import unittest

import test_experimental_signer_job_observation as fixture
import experimental_signer_source_observation as source


class FakeS3:
    def __init__(self, pins, data):
        self.meta = fixture.Meta('https://s3.us-east-1.amazonaws.com')
        self.pins, self.data, self.calls, self.streams = pins, data, [], []
        self.version = pins.version
        self.length = len(data)

    def get_object(self, **kwargs):
        self.calls.append(kwargs)
        body = io.BytesIO(self.data)
        self.streams.append(body)
        return {'VersionId': self.version, 'ContentLength': self.length, 'Body': body}


class SignerSourceObservationTests(unittest.TestCase):
    def setUp(self):
        self.f = fixture.SignerJobObservationTests('test_matching_metadata_yields_only_a_digest')
        self.f.setUp()
        self.data = b'synthetic source bytes'
        self.pins = source.SourcePins(self.f.p, 'issue-868-fixture', 'fixture/source.zip',
                                      'v1', hashlib.sha256(self.data).hexdigest())
        self.f.signer.job['source'] = {'s3': {'bucketName': self.pins.bucket,
                                              'key': self.pins.key, 'version': self.pins.version}}
        self.s3 = FakeS3(self.pins, self.data)

    def observe(self, pins=None):
        return source.observe_source(self.f.sts, self.f.signer, self.s3, pins or self.pins,
                                     clock=lambda: self.f.now)

    def test_matching_job_and_pinned_version_produce_only_digest(self):
        self.assertRegex(self.observe(), r'^[0-9a-f]{64}$')
        self.assertFalse(hasattr(source, 'verify'))
        self.assertEqual(self.s3.calls, [{'Bucket': self.pins.bucket, 'Key': self.pins.key,
                                         'VersionId': self.pins.version,
                                         'ExpectedBucketOwner': self.f.p.account}] * 2)
        self.assertTrue(all(stream.closed for stream in self.s3.streams))

    def test_prepared_live_fixture_source_key_is_accepted(self):
        self.pins = replace(self.pins, key='source/fixture.zip')
        self.f.signer.job['source']['s3']['key'] = self.pins.key
        self.assertRegex(self.observe(), r'^[0-9a-f]{64}$')
        with self.assertRaises(source.SourceObservationError):
            self.observe(replace(self.pins, key='source/other.zip'))

    def test_source_job_location_or_version_mismatch_denied(self):
        for changes in ({'bucketName': 'issue-868-other'}, {'key': 'fixture/other.zip'},
                        {'version': 'v2'}):
            with self.subTest(changes=changes):
                self.setUp()
                self.f.signer.job['source']['s3'].update(changes)
                with self.assertRaises(source.SourceObservationError): self.observe()
                self.assertEqual(self.s3.calls, [])

    def test_changed_bytes_version_and_response_length_denied(self):
        for field, value in (('data', b'forged source bytes'), ('version', 'v2'),
                             ('length', len(self.data) + 1), ('length', source._MAX_SOURCE + 1)):
            with self.subTest(field=field):
                self.setUp()
                setattr(self.s3, field, value)
                with self.assertRaises(source.SourceObservationError): self.observe()
                self.assertTrue(all(stream.closed for stream in self.s3.streams))

    def test_changed_source_between_reads_is_denied(self):
        original = self.s3.get_object
        def changed(**kwargs):
            response = original(**kwargs)
            self.s3.data = b'forged source bytes'
            self.s3.length = len(self.s3.data)
            return response
        self.s3.get_object = changed
        with self.assertRaises(source.SourceObservationError): self.observe()

    def test_pins_expiry_and_endpoint_are_required(self):
        for pins in (replace(self.pins, bucket='other-bucket'),
                     replace(self.pins, version=''), replace(self.pins, version='null'),
                     replace(self.pins, sha256='f' * 63)):
            with self.subTest(pins=pins), self.assertRaises(source.SourceObservationError):
                self.observe(pins)
        self.f.signer.job['status'] = 'Failed'
        with self.assertRaises(source.SourceObservationError): self.observe()
        self.setUp()
        self.s3.meta.endpoint_url = 'https://attacker.invalid'
        with self.assertRaises(source.SourceObservationError): self.observe()

    def test_matching_source_does_not_prove_signer_custody_or_signed_output(self):
        before = self.observe()
        self.f.signer.fixture_permissions['authorized'].append('unreviewed')
        # The signer API's output package location is outside this source-only
        # check; it must be authenticated and bound separately.
        self.f.signer.job['signedObject'] = {'s3': {'bucketName': 'other', 'key': 'other.zip'}}
        self.assertEqual(self.observe(), before)


if __name__ == '__main__':
    unittest.main()
