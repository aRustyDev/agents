"""Combined fake-client fixture; this is not a Signer provenance verifier."""
from dataclasses import replace
import hashlib
import unittest

import test_experimental_signer_output_observation as fixture
import test_experimental_signer_source_observation as sources
import experimental_signer_artifact_observation as artifact
import experimental_signer_source_observation as source


class FakeS3:
    def __init__(self, source_client, output_client):
        self.meta = source_client.meta
        self.source, self.output = source_client, output_client

    def get_object(self, **kwargs):
        if kwargs['Key'] == self.source.pins.key:
            return self.source.get_object(**kwargs)
        return self.output.get_object(**kwargs)


class SignerArtifactObservationTests(unittest.TestCase):
    def setUp(self):
        self.f = fixture.SignerOutputObservationTests('test_matching_metadata_and_versioned_bytes_return_only_a_digest')
        self.f.setUp()
        self.data = b'synthetic source bytes'
        self.source_pins = source.SourcePins(self.f.job.p, 'issue-868-fixture', 'fixture/source.zip',
                                             'source-version', hashlib.sha256(self.data).hexdigest())
        self.f.job.signer.job['source'] = {'s3': {'bucketName': self.source_pins.bucket,
                                                 'key': self.source_pins.key,
                                                 'version': self.source_pins.version}}
        self.source_s3 = sources.FakeS3(self.source_pins, self.data)
        self.s3 = FakeS3(self.source_s3, self.f.s3)
        self.pins = artifact.ArtifactPins(self.source_pins, self.f.pins)

    def observe(self, pins=None):
        return artifact.observe_artifact(self.f.job.sts, self.f.iam, self.f.lambda_client,
                                          self.f.job.signer, self.s3, pins or self.pins,
                                          clock=lambda: self.f.job.now)

    def test_matching_job_source_and_output_yield_only_a_digest(self):
        self.assertRegex(self.observe(), r'^[0-9a-f]{64}$')
        self.assertFalse(hasattr(artifact, 'verify'))
        self.assertEqual(len(self.source_s3.calls), 4)
        self.assertEqual(len(self.f.s3.calls), 4)
        self.assertTrue(all(s.closed for s in self.source_s3.streams + self.f.s3.streams))

    def test_same_byte_reupload_with_new_pin_does_not_establish_writer(self):
        # Model an independent writer storing the same package in a new
        # version. Signer still reports only the output bucket and key.
        original = self.observe()
        replacement = replace(self.f.pins, version='independently-written-version')
        self.f.s3.version = replacement.version
        reuploaded = self.observe(replace(self.pins, output=replacement))

        self.assertRegex(original, r'^[0-9a-f]{64}$')
        self.assertRegex(reuploaded, r'^[0-9a-f]{64}$')
        self.assertNotEqual(original, reuploaded)
        self.assertEqual(self.f.s3.data, self.f.package)
        self.assertNotIn('version', self.f.job.signer.job['signedObject']['s3'])
        self.assertEqual([call['VersionId'] for call in self.f.s3.calls],
                         [self.f.pins.version] * 4 + [replacement.version] * 4)
        self.assertEqual([call['VersionId'] for call in self.source_s3.calls],
                         [self.source_pins.version] * 8)
        self.assertTrue(all(stream.closed for stream in self.source_s3.streams + self.f.s3.streams))

    def test_different_source_job_or_requester_is_rejected_before_reads(self):
        for change in ({'job_id': 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb'},
                       {'requested_by': self.f.job.p.requested_by + '-other'},
                       {'reader_role_id': 'AROA' + 'Z' * 16}):
            with self.subTest(change=change):
                other = replace(self.source_pins.signer, **change)
                with self.assertRaises(artifact.ArtifactObservationError):
                    self.observe(replace(self.pins, source=replace(self.source_pins, signer=other)))
                self.assertEqual(self.source_s3.calls, [])
                self.assertEqual(self.f.s3.calls, [])

    def test_source_change_during_repeated_observation_fails(self):
        original = self.source_s3.get_object
        def changed(**kwargs):
            result = original(**kwargs)
            if len(self.source_s3.calls) == 2:
                self.source_s3.data = b'changed source'
                self.source_s3.length = len(self.source_s3.data)
            return result
        self.source_s3.get_object = changed
        with self.assertRaises(artifact.ArtifactObservationError):
            self.observe()

    def test_output_change_during_repeated_observation_fails(self):
        original = self.f.s3.get_object
        def changed(**kwargs):
            result = original(**kwargs)
            if len(self.f.s3.calls) == 2:
                self.f.s3.data = b'changed output'
                self.f.s3.length = len(self.f.s3.data)
            return result
        self.f.s3.get_object = changed
        with self.assertRaises(artifact.ArtifactObservationError):
            self.observe()

    def test_missing_or_invalid_inner_pins_fail_closed(self):
        for pins in (None, artifact.ArtifactPins(None, self.f.pins),
                     replace(self.pins, output=replace(self.f.pins, version='null'))):
            with self.subTest(pins=pins), self.assertRaises(artifact.ArtifactObservationError):
                artifact.observe_artifact(self.f.job.sts, self.f.iam, self.f.lambda_client,
                                          self.f.job.signer, self.s3, pins, clock=lambda: self.f.job.now)


if __name__ == '__main__':
    unittest.main()
