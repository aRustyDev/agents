"""Inspect synthetic Signer profile/job metadata; never authorize recovery.

This unwired fixture needs separately authenticated clients, endpoint and pin
provenance, a trusted clock, and protection of the signer and its administrators.
It does not inspect effective signing permissions, custody, source artifact
truth, or intervening/future changes. Two matching reads do not prove freshness,
administrative isolation, revocation completeness, or remote settlement.
The caller must separately bind the job ID and profile to the observed function;
this component never reads function configuration or signed artifact bytes.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import re
import uuid


class SignerObservationError(RuntimeError):
    """The synthetic signer metadata is invalid, unavailable, or changed."""


@dataclass(frozen=True)
class SignerPins:
    account: str
    region: str
    reader_role_id: str
    profile_version_arn: str
    job_id: str
    requested_by: str


def _validate(p):
    if (type(p) is not SignerPins or type(p.account) is not str or not re.fullmatch(r'[0-9]{12}', p.account)
            or type(p.region) is not str or not re.fullmatch(r'[a-z]{2}(?:-gov)?-[a-z]+-[0-9]+', p.region)
            or type(p.reader_role_id) is not str or not re.fullmatch(r'AROA[A-Z0-9]{12,32}', p.reader_role_id)
            or type(p.profile_version_arn) is not str or type(p.job_id) is not str
            or str(uuid.UUID(p.job_id)) != p.job_id or type(p.requested_by) is not str):
        raise ValueError('Invalid fixture pins')
    pattern = (rf'arn:aws:signer:{re.escape(p.region)}:{p.account}:/signing-profiles/'
               r'(issue_868_[A-Za-z0-9_]{1,54}|issue868_real_fixture_[0-9a-f]{16})/([A-Za-z0-9]{10})')
    match = re.fullmatch(pattern, p.profile_version_arn)
    requester = rf'arn:aws:(?:iam::{p.account}:role/issue-868-[A-Za-z0-9_+=,.@-]+|sts::{p.account}:assumed-role/issue-868-[A-Za-z0-9_+=,.@-]+/[A-Za-z0-9_+=,.@-]+)'
    if match is None or not re.fullmatch(requester, p.requested_by):
        raise ValueError('Invalid synthetic profile or requester')
    return match.group(1), match.group(2)


def _time(clock):
    now = clock()
    if type(now) is not datetime or now.tzinfo is None or now.utcoffset() is None:
        raise ValueError('Fixture clock unavailable')
    return now.astimezone(timezone.utc)


def _read(sts, signer, p, name, version, clock):
    who = sts.get_caller_identity()
    if (type(who) is not dict or who.get('Account') != p.account
            or type(who.get('UserId')) is not str
            or not re.fullmatch(re.escape(p.reader_role_id) + r':[A-Za-z0-9_+=,.@-]{2,64}', who['UserId'])
            or type(who.get('Arn')) is not str
            or not re.fullmatch(rf'arn:aws:sts::{p.account}:assumed-role/[A-Za-z0-9_+=,.@-]+/'
                                + re.escape(who['UserId'].split(':', 1)[1]), who['Arn'])):
        raise ValueError('Wrong fixture observer')
    profile = signer.get_signing_profile(profileName=name, profileOwner=p.account)
    if (type(profile) is not dict or profile.get('profileName') != name
            or profile.get('profileVersion') != version or profile.get('profileVersionArn') != p.profile_version_arn
            or profile.get('platformId') != 'AWSLambda-SHA384-ECDSA' or profile.get('status') != 'Active'
            or profile.get('revocationRecord') not in (None, {})):
        raise ValueError('Profile unavailable or changed')
    job = signer.describe_signing_job(jobId=p.job_id)
    if (type(job) is not dict or job.get('jobId') != p.job_id or job.get('jobOwner') != p.account
            or job.get('profileName') != name or job.get('profileVersion') != version
            or job.get('platformId') != 'AWSLambda-SHA384-ECDSA' or job.get('status') != 'Succeeded'
            or job.get('requestedBy') != p.requested_by or job.get('revocationRecord') not in (None, {})):
        raise ValueError('Job unavailable or changed')
    expires = job.get('signatureExpiresAt')
    if type(expires) is not datetime or expires.tzinfo is None or expires.utcoffset() is None:
        raise ValueError('Missing fixture expiry')
    expires = expires.astimezone(timezone.utc)
    if expires <= _time(clock):
        raise ValueError('Fixture signature expired')
    return {'observer': who['UserId'], 'profile': p.profile_version_arn, 'job': p.job_id,
            'requester': p.requested_by, 'expires': expires.isoformat()}


def observe(sts, signer, pins, *, clock=lambda: datetime.now(timezone.utc)):
    """Return a nonsecret digest of matching fixture reads, not authorization."""
    try:
        name, version = _validate(pins)
        if (not callable(clock) or sts.meta.endpoint_url != f'https://sts.{pins.region}.amazonaws.com'
                or signer.meta.endpoint_url != f'https://signer.{pins.region}.amazonaws.com'):
            raise ValueError('Fixture endpoint unavailable')
        first = _read(sts, signer, pins, name, version, clock)
        second = _read(sts, signer, pins, name, version, clock)
        if first != second:
            raise ValueError('Fixture metadata changed')
        raw = json.dumps(first, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii')
        return hashlib.sha256(b'issue-868/signer-job-observation/v1\0' + raw).hexdigest()
    except Exception:
        raise SignerObservationError('Fixture signer observation unavailable or changed') from None
