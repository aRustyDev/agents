"""Read-only API Gateway control-plane observation; not a qualified fence.

The injected STS and API Gateway clients must use the same independently
reviewed credentials, genuine AWS regional endpoints and verified TLS. A
client object can fabricate its metadata and responses, so this module cannot
authenticate a malicious client or prove exclusive administration. The
observed API configuration can change immediately after the read. In
particular, current control-plane settings do not prove the configuration of
an already deployed API Gateway stage or its effective IAM permissions.

This module never invokes the API, creates resources, validates a recovery
outcome, or authorizes a GitHub effect. It must not be used as the sole
account-to-API binding or as an admission or authorization fence.
"""
from dataclasses import dataclass
import hashlib
import json
import re


class BindingObservationError(Exception):
    """A pinned control-plane identity or observation is unavailable."""


@dataclass(frozen=True)
class BindingConfig:
    account_id: str
    role_id: str
    region: str
    api_id: str
    stage: str
    deployment_id: str
    endpoint_disabled: bool


@dataclass(frozen=True)
class BindingObservation:
    """Nonsecret comparison evidence, not an authorization decision."""
    account_id: str
    role_id: str
    region: str
    api_id: str
    stage: str
    deployment_id: str
    config_digest: str


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate key')
        result[key] = value
    return result


def _validate_config(config):
    if (type(config) is not BindingConfig
            or type(config.account_id) is not str or not re.fullmatch(r'[0-9]{12}', config.account_id)
            or type(config.role_id) is not str or not re.fullmatch(r'AROA[A-Z0-9]{12,32}', config.role_id)
            or type(config.region) is not str or not re.fullmatch(r'[a-z]{2}-[a-z]+-[0-9]+', config.region)
            or type(config.api_id) is not str or not re.fullmatch(r'[a-z0-9]{10}', config.api_id)
            or type(config.stage) is not str or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', config.stage)
            or type(config.deployment_id) is not str or not re.fullmatch(r'[a-z0-9]{1,20}', config.deployment_id)
            or type(config.endpoint_disabled) is not bool):
        raise BindingObservationError('Invalid control-plane binding configuration')


def _client(client, service, region):
    meta = client.meta
    if (meta.region_name != region or meta.endpoint_url != f'https://{service}.{region}.amazonaws.com'):
        raise BindingObservationError('Unexpected control-plane endpoint')


def _identity(sts, config):
    result = sts.get_caller_identity()
    if type(result) is not dict or result.get('Account') != config.account_id:
        raise BindingObservationError('Unexpected control-plane account')
    user = result.get('UserId')
    arn = result.get('Arn')
    if type(user) is not str or type(arn) is not str:
        raise BindingObservationError('Unexpected control-plane identity')
    match = re.fullmatch(re.escape(config.role_id) + r':([A-Za-z0-9_+=,.@-]{2,64})', user)
    if (match is None or not re.fullmatch(r'arn:aws:sts::' + config.account_id
            + r':assumed-role/[A-Za-z0-9_+=,.@-]{1,64}/' + re.escape(match.group(1)), arn)):
        raise BindingObservationError('Unexpected control-plane role')
    return user, arn


def _view(gateway, config):
    api = gateway.get_rest_api(restApiId=config.api_id)
    stage = gateway.get_stage(restApiId=config.api_id, stageName=config.stage)
    if (type(api) is not dict or api.get('id') != config.api_id
            or type(api.get('disableExecuteApiEndpoint')) is not bool
            or api['disableExecuteApiEndpoint'] is not config.endpoint_disabled
            or type(api.get('endpointConfiguration')) is not dict
            or api['endpointConfiguration'].get('types') != ['REGIONAL']
            or type(api.get('policy')) is not str or not 0 < len(api['policy']) <= 32768
            or type(stage) is not dict or stage.get('stageName') != config.stage
            or stage.get('deploymentId') != config.deployment_id
            or stage.get('variables') not in (None, {}) or stage.get('canarySettings') not in (None, {})):
        raise BindingObservationError('Unexpected API or stage configuration')
    policy = json.loads(api['policy'], object_pairs_hook=_unique,
                        parse_constant=lambda _: (_ for _ in ()).throw(ValueError('invalid constant')))
    if type(policy) is not dict:
        raise BindingObservationError('Invalid API policy')
    value = {'api_id': config.api_id, 'stage': config.stage, 'deployment_id': config.deployment_id,
             'endpoint_disabled': config.endpoint_disabled, 'endpoint_types': ['REGIONAL'], 'policy': policy}
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True,
                      allow_nan=False).encode('ascii')


def observe(sts, gateway, config):
    """Observe pinned account/role and API identity twice without any writes.

    Both clients and their credential provenance are trusted inputs. A stable
    response is only an observation: this does not inspect the deployed
    stage's methods, effective policies, direct Lambda access or future changes.
    """
    try:
        _validate_config(config)
        _client(sts, 'sts', config.region)
        _client(gateway, 'apigateway', config.region)
        identity = _identity(sts, config)
        first = _view(gateway, config)
        second = _view(gateway, config)
        if first != second or identity != _identity(sts, config):
            raise BindingObservationError('Control-plane observation changed')
        digest = hashlib.sha256(b'issue-868/aws-binding-observation/v1\0' + first).hexdigest()
        return BindingObservation(config.account_id, config.role_id, config.region, config.api_id,
                                  config.stage, config.deployment_id, digest)
    except Exception:
        # SDK failures and policy contents may contain credentials or account
        # metadata. Do not expose provider exception text or raw policy.
        raise BindingObservationError('Control-plane observation unavailable') from None
