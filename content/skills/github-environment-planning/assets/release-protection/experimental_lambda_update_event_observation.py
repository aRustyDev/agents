"""Fixture-only comparison of a supplied CloudTrail Lambda update event.

The caller supplies both the event and pins. This function authenticates neither
CloudTrail nor its history or pins; it cannot prove who wrote an S3 version,
that Enforce remained attached, that the update completed, or that a recovery
or release operation is authorized. The recorded event may be replayed or forged.
"""
from dataclasses import dataclass
from datetime import datetime
import base64
import hashlib
import json
import re
import uuid


class EventObservationError(RuntimeError):
    """The synthetic event or caller-supplied pins do not match."""


@dataclass(frozen=True)
class UpdateEventPins:
    account: str
    fixture_token: str
    deployer_role_id: str
    job_id: str
    profile_version: str
    object_version: str
    code_sha256: str
    event_id: str
    request_id: str
    event_time: str
    input_revision: str
    output_revision: str


def _uuid(value):
    return isinstance(value, str) and str(uuid.UUID(value)) == value


def _validate(p):
    if (type(p) is not UpdateEventPins or not re.fullmatch(r'[0-9]{12}', p.account)
            or not re.fullmatch(r'[0-9a-f]{16}', p.fixture_token)
            or not re.fullmatch(r'AROA[A-Z0-9]{12,32}', p.deployer_role_id)
            or not re.fullmatch(r'[A-Za-z0-9]{10}', p.profile_version)
            or not all(_uuid(x) for x in (p.job_id, p.event_id, p.request_id,
                                          p.input_revision, p.output_revision))
            or not isinstance(p.object_version, str) or p.object_version == 'null'
            or not 1 <= len(p.object_version) <= 1024
            or any(ord(ch) < 33 or ord(ch) > 126 for ch in p.object_version)):
        raise ValueError('invalid fixture pins')
    if not isinstance(p.event_time, str):
        raise ValueError('invalid event time')
    parsed_time = datetime.strptime(p.event_time, '%Y-%m-%dT%H:%M:%SZ')
    if parsed_time.strftime('%Y-%m-%dT%H:%M:%SZ') != p.event_time:
        raise ValueError('noncanonical event time')
    if not isinstance(p.code_sha256, str) or len(base64.b64decode(p.code_sha256, validate=True)) != 32:
        raise ValueError('invalid digest')


def observe_event(event, pins):
    """Return an observation digest; this is not an authorization decision."""
    try:
        _validate(pins)
        if type(event) is not dict:
            raise ValueError('invalid event')
        name = 'issue-868-real-signer-' + pins.fixture_token
        actor = f'arn:aws:sts::{pins.account}:assumed-role/{name}-deployer/synthetic-deployer'
        job = f'arn:aws:signer:us-east-1:{pins.account}:/signing-jobs/{pins.job_id}'
        profile = (f'arn:aws:signer:us-east-1:{pins.account}:/signing-profiles/'
                   f'issue868_real_fixture_{pins.fixture_token}/{pins.profile_version}')
        function = f'arn:aws:lambda:us-east-1:{pins.account}:function:{name}'
        bucket = name + '-' + pins.account
        identity, request, response = event['userIdentity'], event['requestParameters'], event['responseElements']
        if (event.get('eventSource') != 'lambda.amazonaws.com'
                or event.get('eventName') != 'UpdateFunctionCode20150331v2'
                or event.get('eventType') != 'AwsApiCall' or event.get('awsRegion') != 'us-east-1'
                or event.get('readOnly') is not False or event.get('managementEvent') is not True
                or event.get('recipientAccountId') != pins.account
                or event.get('eventID') != pins.event_id or event.get('requestID') != pins.request_id
                or event.get('eventTime') != pins.event_time or event.get('errorCode') is not None
                or event.get('errorMessage') is not None):
            raise ValueError('event metadata differs')
        if (identity.get('type') != 'AssumedRole' or identity.get('accountId') != pins.account
                or identity.get('arn') != actor
                or identity.get('principalId') != pins.deployer_role_id + ':synthetic-deployer'):
            raise ValueError('actor differs')
        if (request.get('functionName') != name or request.get('s3Bucket') != bucket
                or request.get('s3Key') != 'signed/' + pins.job_id + '.zip'
                or request.get('s3ObjectVersion') != pins.object_version
                or request.get('revisionId') != pins.input_revision
                or request.get('dryRun') is not False or request.get('publish') is not False):
            raise ValueError('request differs')
        if (response.get('functionArn') != function or response.get('codeSha256') != pins.code_sha256
                or response.get('signingJobArn') != job or response.get('signingProfileVersionArn') != profile
                or response.get('revisionId') != pins.output_revision
                or response.get('lastUpdateStatus') != 'InProgress'):
            raise ValueError('response differs')
        observed = {'eventID': pins.event_id, 'requestID': pins.request_id, 'eventTime': pins.event_time,
                    'account': pins.account, 'actor': actor, 'principalId': identity['principalId'],
                    'function': function, 'bucket': bucket, 'key': request['s3Key'],
                    'version': pins.object_version, 'digest': pins.code_sha256, 'job': job,
                    'profile': profile, 'inputRevision': pins.input_revision,
                    'outputRevision': pins.output_revision, 'updateStatus': 'InProgress'}
        raw = json.dumps(observed, sort_keys=True, separators=(',', ':')).encode('ascii')
        return hashlib.sha256(b'issue-868/lambda-update-event-observation/v1\0' + raw).hexdigest()
    except Exception:
        raise EventObservationError('Fixture update event unavailable or differs') from None
