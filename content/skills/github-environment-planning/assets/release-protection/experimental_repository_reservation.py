"""Fixture-only durable repository reservation; this is not a GitHub fence."""
from dataclasses import dataclass
import hashlib
import json
import re
from urllib.parse import urlsplit

import experimental_aws_ingress as ingress
import experimental_dynamodb_journal as dynamo


class ReservationError(Exception):
    pass


@dataclass(frozen=True)
class Principal:
    role_id: str


@dataclass(frozen=True)
class ReserveRequest:
    request_id: str
    expected_revision: int


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False)


def _origin(value):
    if type(value) is not str or len(value) > 253:
        raise ReservationError('Invalid origin')
    url = urlsplit(value)
    if (not url.hostname or value != f'https://{url.hostname}'
            or not re.fullmatch(r'[a-z0-9.-]+', url.hostname)
            or any(not p or p.startswith('-') or p.endswith('-') for p in url.hostname.split('.'))):
        raise ReservationError('Invalid origin')
    return value


def domain_for_origin(origin):
    return hashlib.sha256(b'issue-868/repository-reservation/v1\0' + _origin(origin).encode('ascii')).hexdigest()


def genesis_entry(origin, repository_id, incarnation):
    """Produce bytes for separately authorized, one-time enrollment only."""
    _origin(origin)
    if (type(repository_id) is not int or not 0 < repository_id < 2**63
            or type(incarnation) is not str or not re.fullmatch(r'[a-f0-9]{64}', incarnation)):
        raise ReservationError('Invalid genesis')
    return _json({'kind': 'genesis', 'version': 1, 'origin': origin, 'repository_id': repository_id,
                  'incarnation': incarnation}).encode('ascii')


def _request_id(value):
    return type(value) is str and re.fullmatch(r'[A-Za-z0-9_-]{16,128}', value) is not None


class ReservationService:
    def __init__(self, journal, *, origin, allowed_origins, repository_id, incarnation, readers, reservers):
        if (type(allowed_origins) is not frozenset or not allowed_origins or origin not in allowed_origins
                or any(_origin(x) != x for x in allowed_origins)):
            raise ReservationError('Origin not allowed')
        ingress._roles(readers)
        ingress._roles(reservers)
        if not reservers <= readers:
            raise ReservationError('Reservers must be readers')
        self._genesis = genesis_entry(origin, repository_id, incarnation)
        self._journal, self.origin, self.repository_id = journal, origin, repository_id
        self._readers, self._reservers = readers, reservers

    def _authorize(self, principal, allowed):
        if type(principal) is not Principal or principal.role_id not in allowed:
            raise ReservationError('Request denied')

    def _read_events(self):
        revision, entries = self._journal.read()
        if (type(revision) is not int or type(entries) is not tuple or revision != len(entries)
                or not entries or entries[0] != self._genesis):
            raise ReservationError('Invalid journal')
        events, previous = [], hashlib.sha256(entries[0]).hexdigest()
        try:
            for sequence, raw in enumerate(entries[1:], 1):
                value = json.loads(raw.decode('ascii'), object_pairs_hook=ingress._unique)
                if (type(value) is not dict or set(value) != {'version', 'sequence', 'previous', 'kind', 'payload'}
                        or type(value['version']) is not int or value['version'] != 1
                        or type(value['sequence']) is not int or value['sequence'] != sequence
                        or value['previous'] != previous or _json(value).encode('ascii') != raw):
                    raise ValueError('invalid envelope')
                events.append(value)
                previous = hashlib.sha256(raw).hexdigest()
        except Exception:
            raise ReservationError('Invalid journal') from None
        return revision, tuple(events)

    def _append_event(self, revision, events, kind, payload):
        previous = hashlib.sha256(self._genesis if not events else _json(events[-1]).encode('ascii')).hexdigest()
        entry = _json({'version': 1, 'sequence': revision, 'previous': previous,
                       'kind': kind, 'payload': payload}).encode('ascii')
        if self._journal.append(revision, entry) is not True:
            raise ReservationError('Append unavailable')

    def _state(self):
        revision, events = self._read_events()
        return revision, events, self._replay_reservation(events)

    def _replay_reservation(self, events):
        reservation = None
        for event in events:
            payload = event['payload']
            if (event['kind'] != 'reservation' or reservation is not None or type(payload) is not dict
                    or set(payload) != {'request_id', 'role_id', 'expected_revision'} or not _request_id(payload['request_id'])
                    or type(payload['expected_revision']) is not int or payload['expected_revision'] != event['sequence']
                    or payload['role_id'] not in self._reservers):
                raise ReservationError('Invalid journal transition')
            reservation = payload
        return reservation

    def status(self, principal):
        self._authorize(principal, self._readers)
        revision, _, reservation = self._state()
        return {'origin': self.origin, 'repository_id': self.repository_id,
                'revision': revision, 'reservation': reservation}

    def reserve(self, principal, request):
        self._authorize(principal, self._reservers)
        if (type(request) is not ReserveRequest or not _request_id(request.request_id)
                or type(request.expected_revision) is not int or request.expected_revision < 1):
            raise ReservationError('Invalid request')
        revision, events, reservation = self._state()
        desired = {'request_id': request.request_id, 'role_id': principal.role_id,
                   'expected_revision': request.expected_revision}
        if reservation is not None:
            reserved = reservation == desired
        elif request.expected_revision != revision:
            reserved = False
        else:
            self._append_event(revision, events, 'reservation', desired)
            revision, reservation, reserved = revision + 1, desired, True
        return {'origin': self.origin, 'repository_id': self.repository_id, 'revision': revision,
                'reservation': reservation, 'reserved': reserved}


class ReservationIngress:
    def __init__(self, config, service):
        self.config = ingress._config(config)
        if type(service) is not ReservationService or service._readers != config.role_ids:
            raise ReservationError('Invalid service')
        self._service = service

    def handle(self, event):
        try:
            method, path = event['httpMethod'], event['path']
            if (method, path) not in {('GET', '/v1/reservations/status'), ('POST', '/v1/reservations')}:
                raise ValueError('route')
            ctx = event['requestContext']
            if (event.get('resource') != path or ctx.get('resourcePath') != path
                    or ctx.get('httpMethod') != method or ctx.get('path') != f'/{self.config.stage}{path}'):
                raise ValueError('route context')
            proxy = dict(event, httpMethod='GET', path='/v1/head', resource='/v1/head', body=None)
            proxy['requestContext'] = dict(ctx, httpMethod='GET', resourcePath='/v1/head', path=f'/{self.config.stage}/v1/head')
            _, role = ingress.GatewayIngress._request(self, proxy)
            principal, body = Principal(role), event.get('body')
            if method == 'GET':
                if body not in (None, ''):
                    raise ValueError('body')
                result = self._service.status(principal)
            else:
                if type(body) is not str or not 0 < len(body.encode('utf-8')) <= 1024:
                    raise ValueError('body')
                value = json.loads(body, object_pairs_hook=ingress._unique,
                                   parse_constant=lambda _: (_ for _ in ()).throw(ValueError('constant')))
                if type(value) is not dict or set(value) != {'request_id', 'expected_revision'} or _json(value) != body:
                    raise ValueError('body')
                result = self._service.reserve(principal, ReserveRequest(**value))
            return ingress._response(200, _json(result))
        except Exception:
            return ingress._response(503, '{"error":"operation unavailable"}')


def build(env, client=None):
    try:
        readers = ingress._roles(ingress._list(env, 'ISSUE868_READER_ROLE_IDS'))
        reservers = ingress._roles(ingress._list(env, 'ISSUE868_RESERVER_ROLE_IDS'))
        config = ingress.IngressConfig(env['ISSUE868_API_ID'], env['ISSUE868_ACCOUNT_ID'], env['ISSUE868_STAGE'], readers)
        raw = env['ISSUE868_REPOSITORY_ID']
        if type(raw) is not str or not re.fullmatch(r'[1-9][0-9]{0,18}', raw):
            raise ValueError('repository')
        origin, incarnation, region = env['ISSUE868_GITHUB_API_ORIGIN'], env['ISSUE868_INCARNATION'], env['ISSUE868_REGION']
        if client is None:
            if env.get('AWS_REGION') != region:
                raise ValueError('region')
            client = dynamo.make_client(region)
        journal = dynamo.DynamoJournal(client, table_arn=env['ISSUE868_TABLE_ARN'], table_id=env['ISSUE868_TABLE_ID'],
                                       region=region, incarnation=incarnation, domain=domain_for_origin(origin), repository_id=int(raw))
        server = ReservationService(journal, origin=origin, allowed_origins=ingress._list(env, 'ISSUE868_ALLOWED_ORIGINS'),
                                    repository_id=int(raw), incarnation=incarnation, readers=readers, reservers=reservers)
        return ReservationIngress(config, server)
    except Exception:
        raise ReservationError('Configuration unavailable') from None


def fixture_lambda_handler(event, context):
    """Only for a fixture with an independently verified invocation fence."""
    try:
        return build(__import__('os').environ).handle(event)
    except Exception:
        return ingress._response(503, '{"error":"operation unavailable"}')


def lambda_handler(event, context):
    return ingress._response(503, '{"error":"operation unavailable"}')
