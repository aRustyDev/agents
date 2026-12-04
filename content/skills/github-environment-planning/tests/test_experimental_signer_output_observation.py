"""Synthetic output binding; no AWS Signer signature is verified here."""
import base64
from dataclasses import replace
import hashlib
import io
import unittest
import zipfile

import test_experimental_signer_job_observation as jobs
import test_experimental_signer_source_observation as sources
import test_experimental_signing_observation as functions
import experimental_signer_output_observation as output


class SignerOutputObservationTests(unittest.TestCase):
    def setUp(self):
        self.job = jobs.SignerJobObservationTests('test_matching_metadata_yields_only_a_digest')
        self.job.setUp()
        self.function = functions.SigningObservationTests('test_matching_fixture_produces_only_a_digest')
        self.function.setUp()
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, 'w') as archive:
            archive.writestr('handler.py', 'def handler(event, context): return None\n')
        self.package = stream.getvalue()
        job_arn = (f'arn:aws:signer:{self.job.p.region}:{self.job.p.account}:'
                   f'/signing-jobs/{self.job.p.job_id}')
        self.fp = replace(self.function.p, reader_role_id=self.job.p.reader_role_id,
                          profile_version_arn=self.job.p.profile_version_arn,
                          signing_job_arn=job_arn,
                          code_sha256=base64.b64encode(hashlib.sha256(self.package).digest()).decode())
        self.iam = functions.FakeIAM(self.fp)
        self.lambda_client = functions.FakeLambda(self.fp)
        self.pins = output.OutputPins(self.job.p, self.fp, 'issue-868-fixture', 'fixture/output.zip', 'v1')
        self.job.signer.job['signedObject'] = {'s3': {'bucketName': self.pins.bucket, 'key': self.pins.key}}
        self.s3 = sources.FakeS3(self.pins, self.package)

    def observe(self, pins=None):
        return output.observe_output(self.job.sts, self.iam, self.lambda_client, self.job.signer,
                                     self.s3, pins or self.pins, clock=lambda: self.job.now)

    def test_matching_metadata_and_versioned_bytes_return_only_a_digest(self):
        self.assertRegex(self.observe(), r'^[0-9a-f]{64}$')
        self.assertFalse(hasattr(output, 'verify'))
        self.assertEqual(self.s3.calls, [{'Bucket': self.pins.bucket, 'Key': self.pins.key,
                                         'VersionId': self.pins.version,
                                         'ExpectedBucketOwner': self.job.p.account}] * 2)
        self.assertTrue(all(stream.closed for stream in self.s3.streams))

    def test_live_signer_output_key_is_bound_to_job_id(self):
        self.pins = replace(self.pins, key=f'signed/{self.job.p.job_id}.zip')
        self.job.signer.job['signedObject']['s3']['key'] = self.pins.key
        self.assertRegex(self.observe(), r'^[0-9a-f]{64}$')
        with self.assertRaises(output.OutputObservationError):
            self.observe(replace(self.pins, key='signed/bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb.zip'))

    def test_job_location_and_function_metadata_mismatches_rejected(self):
        for change in ({'bucketName': 'issue-868-other'}, {'key': 'fixture/other.zip'}):
            with self.subTest(change=change):
                self.setUp()
                self.job.signer.job['signedObject']['s3'].update(change)
                with self.assertRaises(output.OutputObservationError): self.observe()
                self.assertFalse(self.s3.calls)
        self.setUp()
        self.lambda_client.function['SigningJobArn'] = self.fp.signing_job_arn + '-other'
        with self.assertRaises(output.OutputObservationError): self.observe()

    def test_version_bytes_and_pins_must_match(self):
        for field, value in (('version', 'v2'), ('data', b'tampered'), ('length', len(self.package) + 1)):
            with self.subTest(field=field):
                self.setUp()
                setattr(self.s3, field, value)
                with self.assertRaises(output.OutputObservationError): self.observe()
                self.assertTrue(all(stream.closed for stream in self.s3.streams))
        self.setUp()
        for p in (replace(self.pins, version='null'), replace(self.pins, version=''),
                  replace(self.pins, function=replace(self.fp, signing_job_arn=self.fp.signing_job_arn + '-other'))):
            with self.subTest(pins=p), self.assertRaises(output.OutputObservationError): self.observe(p)

    def test_later_change_and_malformed_endpoint_fail(self):
        original = self.s3.get_object
        def changed(**kwargs):
            value = original(**kwargs)
            self.s3.data = b'tampered'
            self.s3.length = len(self.s3.data)
            return value
        self.s3.get_object = changed
        with self.assertRaises(output.OutputObservationError): self.observe()
        self.setUp()
        self.s3.meta.endpoint_url = 'https://invalid.example'
        with self.assertRaises(output.OutputObservationError): self.observe()

    def test_matching_reuploaded_bytes_do_not_prove_signer_wrote_the_pinned_version(self):
        # Model an independently written version with identical bytes. Signer
        # reports the same output bucket/key in both cases but no VersionId.
        original = self.observe()
        replacement = replace(self.pins, version='independently-written-version')
        self.s3.version = replacement.version
        reuploaded = self.observe(replacement)
        self.assertRegex(original, r'^[0-9a-f]{64}$')
        self.assertRegex(reuploaded, r'^[0-9a-f]{64}$')
        self.assertNotEqual(original, reuploaded)
        self.assertEqual(self.s3.data, self.package)
        self.assertNotIn('version', self.job.signer.job['signedObject']['s3'])
        self.assertEqual([call['VersionId'] for call in self.s3.calls],
                         [self.pins.version] * 2 + [replacement.version] * 2)

    def test_signer_output_does_not_bind_an_s3_version(self):
        # The Signer response contains only bucket/key. Even exact bytes from a
        # separately pinned version do not prove that the job wrote that version.
        self.assertRegex(self.observe(), r'^[0-9a-f]{64}$')
        self.assertNotIn('version', self.job.signer.job['signedObject']['s3'])


if __name__ == '__main__':
    unittest.main()
