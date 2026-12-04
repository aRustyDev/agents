"""Inspect a synthetic Signer output location, S3 version and Lambda digest.

This unwired fixture does not verify a signature, trust signer custody, prove
the source or output was produced by the job, establish independent pins or
freshness, or authorize a release. DescribeSigningJob identifies an output
bucket/key but does not identify its S3 VersionId. The supplied version must
therefore be independently authenticated; matching bytes cannot establish that
Signer wrote that version. The caller must independently protect all clients,
credentials, endpoints, clock, pins, administrators and the observed state.
"""
import base64
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import re

import experimental_signer_job_observation as job_observation
import experimental_signing_observation as function_observation

_MAX_PACKAGE = 1024 * 1024


class OutputObservationError(RuntimeError):
    """The synthetic output or independently supplied pins differ."""


@dataclass(frozen=True)
class OutputPins:
    signer: job_observation.SignerPins
    function: function_observation.SigningPins
    bucket: str
    key: str
    version: str


def _validate(p):
    if (type(p) is not OutputPins or type(p.signer) is not job_observation.SignerPins
            or type(p.function) is not function_observation.SigningPins
            or type(p.bucket) is not str or not re.fullmatch(r'issue-868-[a-z0-9-]{3,53}', p.bucket)
            or p.bucket.endswith('-') or type(p.key) is not str
            or not (p.key == f'signed/{p.signer.job_id}.zip'
                    or re.fullmatch(r'fixture/[A-Za-z0-9_.-]{1,120}\.zip', p.key))
            or type(p.version) is not str or not 1 <= len(p.version) <= 1024
            or p.version == 'null' or not re.fullmatch(r'[A-Za-z0-9._+=/-]+', p.version)):
        raise ValueError('Invalid fixture output pins')
    job_observation._validate(p.signer)
    function_observation._pins(p.function)
    expected_job = f'arn:aws:signer:{p.signer.region}:{p.signer.account}:/signing-jobs/{p.signer.job_id}'
    if (p.function.account != p.signer.account or p.function.region != p.signer.region
            or p.function.reader_role_id != p.signer.reader_role_id
            or p.function.profile_version_arn != p.signer.profile_version_arn
            or p.function.signing_job_arn != expected_job):
        raise ValueError('Fixture job and function pins differ')


def _read(sts, iam, client, signer, s3, pins, clock):
    job_digest = job_observation.observe(sts, signer, pins.signer, clock=clock)
    function_digest = function_observation.observe(sts, iam, client, pins.function)
    job = signer.describe_signing_job(jobId=pins.signer.job_id)
    expected_output = {'s3': {'bucketName': pins.bucket, 'key': pins.key}}
    if (type(job) is not dict or job.get('jobId') != pins.signer.job_id
            or job.get('jobOwner') != pins.signer.account or job.get('signedObject') != expected_output):
        raise ValueError('Signer output location differs')
    response = s3.get_object(Bucket=pins.bucket, Key=pins.key, VersionId=pins.version,
                             ExpectedBucketOwner=pins.signer.account)
    if type(response) is not dict:
        raise ValueError('Fixture output unavailable')
    body = response.get('Body')
    if not callable(getattr(body, 'read', None)) or not callable(getattr(body, 'close', None)):
        raise ValueError('Fixture output stream unavailable')
    try:
        if (response.get('VersionId') != pins.version or type(response.get('ContentLength')) is not int
                or not 0 < response['ContentLength'] <= _MAX_PACKAGE):
            raise ValueError('Fixture output identity differs')
        data = body.read(_MAX_PACKAGE + 1)
    finally:
        body.close()
    if (type(data) is not bytes or len(data) != response['ContentLength']
            or base64.b64encode(hashlib.sha256(data).digest()).decode('ascii') != pins.function.code_sha256):
        raise ValueError('Fixture output bytes differ')
    return {'job': job_digest, 'function': function_digest, 'bucket': pins.bucket,
            'key': pins.key, 'version': pins.version, 'code_sha256': pins.function.code_sha256}


def observe_output(sts, iam, client, signer, s3, pins, *, clock=lambda: datetime.now(timezone.utc)):
    """Return only a fixture digest; this is not an authorization decision."""
    try:
        _validate(pins)
        if not callable(clock) or s3.meta.endpoint_url != f'https://s3.{pins.signer.region}.amazonaws.com':
            raise ValueError('Fixture output endpoint unavailable')
        first = _read(sts, iam, client, signer, s3, pins, clock)
        second = _read(sts, iam, client, signer, s3, pins, clock)
        if first != second:
            raise ValueError('Fixture output changed')
        raw = json.dumps(first, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii')
        return hashlib.sha256(b'issue-868/signer-output-observation/v1\0' + raw).hexdigest()
    except Exception:
        raise OutputObservationError('Fixture output observation unavailable or changed') from None
