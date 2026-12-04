"""Fixture-only inspection of a Lambda writer's code-signing configuration.

This is not an admission fence or a recovery verifier. Injected clients,
credential provenance, endpoints and administrator separation must be protected
independently. Two equal observations do not prevent change and restoration
between or after reads, authenticate historical execution, prove artifact
provenance, exclude alternate writers or establish witness freshness. Never use
the returned digest to authorize a release. No AWS resource is modified here.
It does not inspect effective IAM policies, aliases, invocation routes, runtime
management or the complete function configuration, and does not independently
check the signing job or profile's current status or signing-key custody.
"""
from dataclasses import dataclass
import base64
import hashlib
import json
import re


class SigningObservationError(RuntimeError):
    """The synthetic configuration cannot be observed against its pins."""


@dataclass(frozen=True)
class SigningPins:
    account: str
    region: str
    reader_role_id: str
    writer_role_arn: str
    writer_role_id: str
    function_arn: str
    code_sha256: str
    signing_config_arn: str
    profile_version_arn: str
    signing_job_arn: str


def _pins(p):
    if (type(p) is not SigningPins or not re.fullmatch(r'[0-9]{12}', p.account)
            or not re.fullmatch(r'[a-z]{2}(?:-gov)?-[a-z]+-[0-9]+', p.region)
            or not re.fullmatch(r'AROA[A-Z0-9]{12,32}', p.reader_role_id)
            or not re.fullmatch(r'AROA[A-Z0-9]{12,32}', p.writer_role_id)
            or p.reader_role_id == p.writer_role_id):
        raise ValueError('Invalid fixture identity')
    prefix = f'arn:aws:lambda:{p.region}:{p.account}:'
    if (not re.fullmatch(re.escape(prefix) + r'function:issue-868-[A-Za-z0-9_-]{1,54}', p.function_arn)
            or not re.fullmatch(re.escape(prefix) + r'code-signing-config:csc-[a-z0-9]{17}', p.signing_config_arn)
            or not re.fullmatch(rf'arn:aws:iam::{p.account}:role/[A-Za-z0-9+=,.@_/-]+', p.writer_role_arn)
            or not re.fullmatch(rf'arn:aws:signer:{p.region}:{p.account}:/signing-profiles/[A-Za-z0-9_]+/[A-Za-z0-9]+', p.profile_version_arn)
            or not re.fullmatch(rf'arn:aws:signer:{p.region}:{p.account}:/signing-jobs/[A-Za-z0-9-]+', p.signing_job_arn)):
        raise ValueError('Invalid fixture ARN')
    if (type(p.code_sha256) is not str or len(base64.b64decode(p.code_sha256, validate=True)) != 32
            or base64.b64encode(base64.b64decode(p.code_sha256, validate=True)).decode() != p.code_sha256):
        raise ValueError('Invalid code digest')


def _read(sts, iam, client, p):
    identity = sts.get_caller_identity()
    if (type(identity) is not dict or identity.get('Account') != p.account
            or type(identity.get('UserId')) is not str
            or not re.fullmatch(re.escape(p.reader_role_id) + r':[A-Za-z0-9_+=,.@-]{2,64}', identity['UserId'])
            or type(identity.get('Arn')) is not str
            or not re.fullmatch(rf'arn:aws:sts::{p.account}:assumed-role/[A-Za-z0-9_+=,.@-]+/'
                                + re.escape(identity['UserId'].split(':', 1)[1]), identity['Arn'])):
        raise ValueError('Unexpected fixture observer')
    role_name = p.writer_role_arn.rsplit('/', 1)[1]
    role = iam.get_role(RoleName=role_name)['Role']
    trust = {'Version': '2012-10-17', 'Statement': [{'Effect': 'Allow',
        'Principal': {'Service': 'lambda.amazonaws.com'}, 'Action': 'sts:AssumeRole'}]}
    if (role.get('Arn') != p.writer_role_arn or role.get('RoleId') != p.writer_role_id
            or role.get('AssumeRolePolicyDocument') != trust):
        raise ValueError('Unexpected fixture writer role')
    config = client.get_function_configuration(FunctionName=p.function_arn)
    if (config.get('FunctionArn') != p.function_arn or config.get('Version') != '$LATEST'
            or config.get('Role') != p.writer_role_arn or config.get('PackageType') != 'Zip'
            or config.get('CodeSha256') != p.code_sha256 or config.get('State') != 'Active'
            or config.get('LastUpdateStatus') != 'Successful'
            or config.get('SigningProfileVersionArn') != p.profile_version_arn
            or config.get('SigningJobArn') != p.signing_job_arn
            or config.get('Layers') not in (None, [])
            or (config.get('Environment') or {}).get('Variables') not in (None, {})
            or type(config.get('RevisionId')) is not str or not config['RevisionId']):
        raise ValueError('Unexpected fixture function configuration')
    attachment = client.get_function_code_signing_config(FunctionName=p.function_arn)
    if (attachment.get('FunctionName') not in (p.function_arn, p.function_arn.rsplit(':', 1)[1])
            or attachment.get('CodeSigningConfigArn') != p.signing_config_arn):
        raise ValueError('Signing configuration not attached')
    signing = client.get_code_signing_config(CodeSigningConfigArn=p.signing_config_arn)['CodeSigningConfig']
    if (signing.get('CodeSigningConfigArn') != p.signing_config_arn
            or signing.get('CodeSigningPolicies') != {'UntrustedArtifactOnDeployment': 'Enforce'}
            or signing.get('AllowedPublishers') != {'SigningProfileVersionArns': [p.profile_version_arn]}
            or type(signing.get('LastModified')) is not str or not signing['LastModified']):
        raise ValueError('Unexpected fixture signing configuration')
    return {'reader': identity['UserId'], 'role_id': role['RoleId'], 'function': p.function_arn,
            'code_sha256': p.code_sha256, 'function_revision': config['RevisionId'],
            'signing_config': p.signing_config_arn, 'signing_modified': signing['LastModified'],
            'profile': p.profile_version_arn, 'job': p.signing_job_arn}


def observe(sts, iam, client, pins):
    """Return a nonsecret fixture digest; never authorize a release or recovery."""
    try:
        _pins(pins)
        for c, url in ((sts, f'https://sts.{pins.region}.amazonaws.com'),
                       (iam, 'https://iam.amazonaws.com'),
                       (client, f'https://lambda.{pins.region}.amazonaws.com')):
            if c.meta.endpoint_url != url:
                raise ValueError('Unexpected fixture endpoint')
        first = _read(sts, iam, client, pins)
        second = _read(sts, iam, client, pins)
        if first != second:
            raise ValueError('Fixture state changed')
        raw = json.dumps(first, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii')
        return hashlib.sha256(b'issue-868/signing-observation/v1\0' + raw).hexdigest()
    except Exception:
        raise SigningObservationError('Fixture signing observation unavailable or changed') from None
