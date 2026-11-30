"""Observe one synthetic Signer source version against separately supplied pins.

This is an unwired fixture reader, not an authorization or recovery verifier.
It does not verify the generated signature or signed package, bind the source to
a running function, prove artifact provenance, signer custody, administrator
isolation, trusted time, quiescence, or freshness. Clients, pins, AWS services,
and both observations must be independently protected. An attacker who can
restore or substitute all of those inputs can make a stale source pass.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import re

import experimental_signer_job_observation as job_observation

_MAX_SOURCE = 1024 * 1024


class SourceObservationError(RuntimeError):
    """The fixture's pinned Signer source was missing, altered, or uncertain."""


@dataclass(frozen=True)
class SourcePins:
    signer: job_observation.SignerPins
    bucket: str
    key: str
    version: str
    sha256: str


def _validate(pins):
    if (type(pins) is not SourcePins or type(pins.signer) is not job_observation.SignerPins
            or type(pins.bucket) is not str or not re.fullmatch(r'issue-868-[a-z0-9-]{3,53}', pins.bucket)
            or pins.bucket.endswith('-') or type(pins.key) is not str
            or not (pins.key == 'source/fixture.zip'
                    or re.fullmatch(r'fixture/[A-Za-z0-9_.-]{1,120}\.zip', pins.key))
            or type(pins.version) is not str or not 1 <= len(pins.version) <= 1024
            or pins.version == 'null'
            or not re.fullmatch(r'[A-Za-z0-9._+=/-]+', pins.version)
            or type(pins.sha256) is not str or not re.fullmatch(r'[0-9a-f]{64}', pins.sha256)):
        raise ValueError('Invalid synthetic source pins')
    job_observation._validate(pins.signer)


def _read(sts, signer, s3, pins, clock):
    job_digest = job_observation.observe(sts, signer, pins.signer, clock=clock)
    job = signer.describe_signing_job(jobId=pins.signer.job_id)
    expected = {'s3': {'bucketName': pins.bucket, 'key': pins.key, 'version': pins.version}}
    if (type(job) is not dict or job.get('jobId') != pins.signer.job_id
            or job.get('jobOwner') != pins.signer.account or job.get('source') != expected):
        raise ValueError('Signer job source differs')
    response = s3.get_object(Bucket=pins.bucket, Key=pins.key, VersionId=pins.version,
                             ExpectedBucketOwner=pins.signer.account)
    if type(response) is not dict:
        raise ValueError('Source object identity unavailable')
    body = response.get('Body')
    if not callable(getattr(body, 'read', None)) or not callable(getattr(body, 'close', None)):
        raise ValueError('Source stream unavailable')
    try:
        if (response.get('VersionId') != pins.version or type(response.get('ContentLength')) is not int
                or not 0 < response['ContentLength'] <= _MAX_SOURCE):
            raise ValueError('Source object identity unavailable')
        data = body.read(_MAX_SOURCE + 1)
    finally:
        body.close()
    if (type(data) is not bytes or len(data) != response['ContentLength']
            or hashlib.sha256(data).hexdigest() != pins.sha256):
        raise ValueError('Source bytes differ')
    return {'job_digest': job_digest, 'bucket': pins.bucket, 'key': pins.key,
            'version': pins.version, 'source_sha256': pins.sha256}


def observe_source(sts, signer, s3, pins, *, clock=lambda: datetime.now(timezone.utc)):
    """Return only a fixture observation digest; never authorize a release."""
    try:
        _validate(pins)
        if not callable(clock) or s3.meta.endpoint_url != f'https://s3.{pins.signer.region}.amazonaws.com':
            raise ValueError('Fixture source endpoint unavailable')
        first = _read(sts, signer, s3, pins, clock)
        second = _read(sts, signer, s3, pins, clock)
        if first != second:
            raise ValueError('Fixture source changed')
        raw = json.dumps(first, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii')
        return hashlib.sha256(b'issue-868/signer-source-observation/v1\0' + raw).hexdigest()
    except Exception:
        raise SourceObservationError('Fixture source observation unavailable or changed') from None
