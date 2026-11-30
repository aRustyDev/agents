"""Experimental REST API Gateway AWS_IAM ingress, with recovery disabled.

API Gateway must authenticate every configured method using AWS_IAM. The
Lambda resource and identity policies must independently exclude *all* direct
invocation and other event sources: a caller who can invoke Lambda directly
can forge the event's requestContext and defeat these checks. This module does
not validate SigV4 and cannot establish those deployment properties itself.
Trusted account administrators must pin and protect configuration, service
code, table identity and caller-role identities independently of the caller.

It is not a GitHub admission or authorization fence. It does not qualify the
recovery verifier or settle remote requests. Only a fixture may use it until
the whole boundary has been independently qualified.

HTTP 200 on a reservation is not itself authorization: the response can carry
``reserved: false``. Before any effect, a future client must authenticate the
response, require the exact Boolean ``reserved: true``, and validate the
complete returned intent against the expected target, domain, repository and
revision. Timeouts, malformed or unauthenticated responses are uncertain and
must not cause an effect or automatic retry. No such client is included here.
"""
from dataclasses import dataclass
import json
import os
import re

import experimental_dynamodb_journal as dynamo
import experimental_history_authority as history
import experimental_journal_service as service


class IngressError(Exception):
    """Invalid trusted ingress settings or unauthorized request."""


@dataclass(frozen=True)
class IngressConfig:
    api_id: str
    account_id: str
    stage: str
    role_ids: frozenset


def _roles(value):
    if (type(value) is not frozenset or not value or len(value) > 32
            or any(type(item) is not str or not re.fullmatch(r'AROA[A-Z0-9]{12,32}', item) for item in value)):
        raise IngressError('Invalid caller roles')
    return value


def _config(value):
    if (type(value) is not IngressConfig or type(value.api_id) is not str
            or not re.fullmatch(r'[a-z0-9]{10}', value.api_id)
            or type(value.account_id) is not str or not re.fullmatch(r'[0-9]{12}', value.account_id)
            or type(value.stage) is not str or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', value.stage)):
        raise IngressError('Invalid ingress configuration')
    _roles(value.role_ids)
    return value


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False)


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate field')
        result[key] = value
    return result


def _response(status, body):
    return {'statusCode': status, 'headers': {'Content-Type': 'application/json', 'Cache-Control': 'no-store'},
            'body': body, 'isBase64Encoded': False}


class GatewayIngress:
    """Convert a trusted API Gateway REST event into one restricted operation."""

    def __init__(self, config, journal_service):
        self.config = _config(config)
        if type(journal_service) is not service.DenyRecoveryJournalService:
            raise IngressError('Invalid journal service')
        if journal_service._readers != config.role_ids:
            raise IngressError('Ingress and service caller roles differ')
        self._service = journal_service

    def handle(self, event):
        try:
            request, role = self._request(event)
        except Exception:
            return _response(403, '{"error":"request denied"}')
        try:
            output = self._service.dispatch(service.ServerPrincipal(role), request)
            return _response(200, output.decode('ascii'))
        except Exception:
            # Includes ambiguous commits. The caller must not perform an effect
            # or retry automatically when the response is unavailable or 503.
            return _response(503, '{"error":"operation unavailable"}')

    def _request(self, event):
        if type(event) is not dict or event.get('isBase64Encoded') is not False:
            raise IngressError('Invalid event')
        ctx = event.get('requestContext')
        if type(ctx) is not dict:
            raise IngressError('Missing gateway context')
        cfg = self.config
        method, path = event.get('httpMethod'), event.get('path')
        if ((method, path) not in {('GET', '/v1/head'), ('GET', '/v1/history'), ('POST', '/v1/intents')}
                or event.get('resource') != path or ctx.get('resourcePath') != path
                or ctx.get('httpMethod') != method or ctx.get('path') != f'/{cfg.stage}{path}'
                or ctx.get('apiId') != cfg.api_id or ctx.get('stage') != cfg.stage
                or ctx.get('accountId') != cfg.account_id
                or event.get('pathParameters') not in (None, {})
                or event.get('queryStringParameters') not in (None, {})
                or event.get('multiValueQueryStringParameters') not in (None, {})):
            raise IngressError('Unexpected gateway route')
        identity = ctx.get('identity')
        if type(identity) is not dict or identity.get('accountId') != cfg.account_id:
            raise IngressError('Missing IAM identity')
        caller, arn = identity.get('caller'), identity.get('userArn')
        if type(caller) is not str or type(arn) is not str:
            raise IngressError('Missing IAM identity')
        match = re.fullmatch(r'(AROA[A-Z0-9]{12,32}):([A-Za-z0-9_+=,.@-]{2,64})', caller)
        if match is None or match.group(1) not in cfg.role_ids:
            raise IngressError('Unrecognized IAM role')
        role, session = match.groups()
        # The caller's stable IAM role ID pins the identity across sessions and
        # rejects a replacement role with the same name. The session in the
        # gateway caller and authenticated ARN must match exactly.
        if not re.fullmatch(r'arn:aws:sts::' + cfg.account_id
                            + r':assumed-role/[A-Za-z0-9_+=,.@-]{1,64}/' + re.escape(session), arn):
            raise IngressError('Unexpected IAM session ARN')
        body = event.get('body')
        if method == 'GET':
            if body not in (None, ''):
                raise IngressError('Unexpected body')
            operation = 'read' if path == '/v1/head' else 'history'
            return _json({'operation': operation}).encode('ascii'), role
        if type(body) is not str or not 0 < len(body.encode('utf-8')) <= 8192:
            raise IngressError('Invalid body')
        value = json.loads(body, object_pairs_hook=_unique,
                           parse_constant=lambda _: (_ for _ in ()).throw(ValueError('invalid constant')))
        if type(value) is not dict or set(value) != {'expected', 'target'} or _json(value) != body:
            raise IngressError('Invalid reservation')
        return _json({'operation': 'reserve', **value}).encode('ascii'), role


def _list(env, name):
    value = env[name]
    if type(value) is not str or not value or len(value) > 8192:
        raise IngressError('Invalid list configuration')
    parts = value.split(',')
    if len(parts) != len(set(parts)) or any(not part for part in parts):
        raise IngressError('Invalid list configuration')
    return frozenset(parts)


def build(env, client=None):
    """Build a fixture handler from explicitly provisioned trusted settings.

    No table or genesis entry is created here; missing state remains blocked.
    An injected client is for deterministic tests only and does not qualify AWS.
    """
    try:
        readers = _roles(_list(env, 'ISSUE868_READER_ROLE_IDS'))
        reservers = _roles(_list(env, 'ISSUE868_RESERVER_ROLE_IDS'))
        config = _config(IngressConfig(env['ISSUE868_API_ID'], env['ISSUE868_ACCOUNT_ID'],
                                       env['ISSUE868_STAGE'], readers))
        repo_raw = env['ISSUE868_REPOSITORY_ID']
        if type(repo_raw) is not str or not re.fullmatch(r'[1-9][0-9]{0,18}', repo_raw):
            raise IngressError('Invalid repository')
        repo = int(repo_raw)
        region = env['ISSUE868_REGION']
        if client is None:
            if env.get('AWS_REGION') != region:
                raise IngressError('Unexpected AWS region')
            client = dynamo.make_client(region)
        journal = dynamo.DynamoJournal(client, table_arn=env['ISSUE868_TABLE_ARN'],
                                       table_id=env['ISSUE868_TABLE_ID'], region=region,
                                       incarnation=env['ISSUE868_INCARNATION'], domain=env['ISSUE868_DOMAIN'],
                                       repository_id=repo)
        authority = history.HistoryAuthority(journal, env['ISSUE868_DOMAIN'], repository_id=repo)
        server = service.DenyRecoveryJournalService(authority, domain=env['ISSUE868_DOMAIN'], repository_id=repo,
                      readers=readers, reservers=reservers, allowed_environments=_list(env, 'ISSUE868_ENVIRONMENTS'),
                      allowed_variables=_list(env, 'ISSUE868_VARIABLES'))
        return GatewayIngress(config, server)
    except Exception:
        raise IngressError('Ingress configuration unavailable') from None


def fixture_lambda_handler(event, context):
    """Fixture only; direct-invocation exclusion must be verified first.

    A forged event can impersonate API Gateway when direct Lambda invocation is
    allowed. Never use this entry point until a separately reviewed, tested
    policy excludes all unapproved direct invocation and event sources.
    """
    try:
        return build(os.environ).handle(event)
    except Exception:
        return _response(503, '{"error":"operation unavailable"}')


def lambda_handler(event, context):
    """Hard-deny entry point; there is no qualified invocation fence yet."""
    return _response(503, '{"error":"operation unavailable"}')
