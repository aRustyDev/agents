"""One-shot GitHub effects under a durable, fixture-only reservation."""

from __future__ import annotations

import hashlib
import http.client
import json
import re
import ssl
from dataclasses import asdict, dataclass
from typing import Protocol

import experimental_checkpoint as checkpoint
import experimental_request_binding as binding


class EffectError(RuntimeError):
    """The request was denied or its outcome requires inspection."""


@dataclass(frozen=True)
class Reservation:
    origin: str
    repository_id: int
    operation_id: str
    generation: int


@dataclass(frozen=True)
class App:
    app_id: int
    installation_id: int
    role: str


@dataclass(frozen=True)
class Lease:
    reservation: Reservation
    app: App
    mint_effect_id: str


@dataclass(frozen=True)
class Request:
    method: str
    path: str
    body: bytes | None
    status: int


@dataclass(frozen=True)
class Effect:
    reservation: Reservation
    effect_id: str
    kind: str
    request_digest: str
    app: App
    mint_effect_id: str | None = None
    target: checkpoint.Target | None = None


class Authority(Protocol):
    """Apply typed transitions in the same journal as the reservation."""

    def prepare(self, effect: Effect) -> bool: ...

    def start(self, effect: Effect) -> bool:
        """Only the invocation that wins the durable transition receives True."""
        ...

    def observe(self, effect: Effect, status: int) -> bool: ...

    def verify_lease(self, lease: Lease) -> bool: ...


_GRANTS = {
    'graph_reader': {'actions': 'read', 'contents': 'read'},
    'metadata_reader': {'actions_variables': 'read'},
    'policy': {'actions': 'read', 'deployments': 'write'},
    'writer': {'actions_variables': 'write'},
}
_GITHUB = 'https://api.github.com'
_MAX_RESPONSE = 2 * 1024 * 1024


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=True, allow_nan=False).encode('ascii')


def _positive(value):
    return type(value) is int and 0 < value < 2**63


def _credential(value):
    if type(value) is not str or not re.fullmatch(r'[!-~]{1,8192}', value):
        raise EffectError('Invalid GitHub credential')
    return value


def _request_digest(reservation, kind, app, request, mint_effect_id, target):
    return hashlib.sha256(_canonical({
        'version': 1,
        'app': asdict(app),
        'kind': kind,
        'origin': reservation.origin,
        'method': request.method,
        'path': request.path,
        'body': request.body.decode('ascii') if request.body is not None else None,
        'status': request.status,
        'mint_effect_id': mint_effect_id,
        'target': asdict(target) if target is not None else None,
    })).hexdigest()


def _mint_request(repository_id, app):
    body = _canonical({'repository_ids': [repository_id], 'permissions': _GRANTS[app.role]})
    return Request('POST', f'/app/installations/{app.installation_id}/access_tokens', body, 201)


_REVOKE = Request('DELETE', '/installation/token', None, 204)


def _write_request(repository, app, target):
    if type(target) is not checkpoint.Target:
        raise EffectError('Invalid fixture write identities')
    if target.kind == 'callback' and target.action == 'reject' and app.role == 'policy':
        kind = 'callback_reject'
    elif target.kind == 'repository_variable' and app.role == 'writer':
        kind = 'variable_patch'
    else:
        raise EffectError('Effect outside fixture scope')
    description = binding.describe(repository, target)
    return kind, Request(description['method'], description['path'], _canonical(description['body']), 204)


class GitHubTransport:
    """One verified TLS request with no redirect, proxy, or retry handling."""

    def request(self, request, credential):
        if (request.method not in ('GET', 'POST', 'PATCH', 'DELETE')
                or not re.fullmatch(r'/[A-Za-z0-9_./-]+', request.path)
                or any(part in ('', '.', '..') for part in request.path[1:].split('/'))):
            raise EffectError('Invalid fixture request')
        conn = http.client.HTTPSConnection('api.github.com', timeout=10,
                                           context=ssl.create_default_context())
        try:
            conn.request(request.method, request.path, body=request.body, headers={
                'Accept': 'application/vnd.github+json',
                'Authorization': 'Bearer ' + _credential(credential),
                'Content-Type': 'application/json',
                'User-Agent': 'repo-init-release-fixture',
                'X-GitHub-Api-Version': '2022-11-28',
            })
            with conn.getresponse() as response:
                data = response.read(_MAX_RESPONSE + 1)
                if len(data) > _MAX_RESPONSE:
                    raise EffectError('Invalid GitHub response size')
                return response.status, data
        finally:
            conn.close()


class FixtureEffectBroker:
    """Derive requests from reviewed fixture and App configuration."""

    def __init__(self, repository, apps, authority: Authority, *, transport=None):
        self._repo = binding._repository(repository)
        self._apps = tuple(apps)
        if (len(self._apps) != len(_GRANTS)
                or any(type(app) is not App or not _positive(app.app_id)
                       or not _positive(app.installation_id) or app.role not in _GRANTS for app in self._apps)
                or {app.role for app in self._apps} != _GRANTS.keys()
                or len({app.app_id for app in self._apps}) != len(_GRANTS)
                or len({app.installation_id for app in self._apps}) != len(_GRANTS)):
            raise EffectError('Distinct fixture Apps and installations are required')
        self._authority = authority
        self._transport = transport if transport is not None else GitHubTransport()
        self._leases: dict[str, tuple[Lease, str]] = {}

    def _send(self, reservation, effect_id, kind, app, request, credential, *,
              validate, mint_effect_id=None, target=None):
        if (type(reservation) is not Reservation or reservation.origin != _GITHUB
                or not _positive(reservation.repository_id) or reservation.repository_id != self._repo.repository_id
                or not _positive(reservation.generation) or type(reservation.operation_id) is not str
                or not re.fullmatch(r'[A-Za-z0-9_-]{16,128}', reservation.operation_id)
                or type(effect_id) is not str or not re.fullmatch(r'[a-f0-9]{32}', effect_id)
                or type(app) is not App or app not in self._apps):
            raise EffectError('Invalid fixture effect identity')
        _credential(credential)
        digest = _request_digest(reservation, kind, app, request, mint_effect_id, target)
        effect = Effect(reservation, effect_id, kind, digest, app, mint_effect_id, target)
        try:
            if self._authority.prepare(effect) is not True or self._authority.start(effect) is not True:
                raise EffectError('Effect did not receive a send permit')
            status, data = self._transport.request(request, credential)
            if type(status) is not int or status != request.status or type(data) is not bytes:
                raise EffectError('GitHub response needs reconciliation')
            result = validate(data)
            if self._authority.observe(effect, status) is not True:
                raise EffectError('Effect observation needs reconciliation')
        except Exception:
            raise EffectError('Effect unavailable or its outcome needs inspection') from None
        return result

    def mint(self, reservation, effect_id, app, app_jwt):
        """Mint a scoped token and return a handle held only in memory."""
        if type(app) is not App or app not in self._apps:
            raise EffectError('Unconfigured fixture App')
        permissions = _GRANTS[app.role]
        request = _mint_request(self._repo.repository_id, app)

        def verify(data):
            value = json.loads(data)
            if (type(value) is not dict
                    or value.get('permissions') != {**permissions, 'metadata': 'read'}
                    or type(value.get('repositories')) is not list or len(value['repositories']) != 1
                    or type(value['repositories'][0]) is not dict
                    or not _positive(value['repositories'][0].get('id'))
                    or value['repositories'][0]['id'] != self._repo.repository_id):
                raise EffectError('GitHub token scope unavailable')
            return _credential(value.get('token'))

        token = self._send(reservation, effect_id, 'token_mint', app, request, app_jwt, validate=verify)
        lease = Lease(reservation, app, effect_id)
        self._leases[effect_id] = (lease, token)
        return lease

    def _token(self, lease):
        if type(lease) is not Lease:
            raise EffectError('Invalid token lease')
        entry = self._leases.get(lease.mint_effect_id)
        if entry is None or entry[0] is not lease:
            raise EffectError('Fixture token lease is unavailable')
        return entry[1]

    def read_opt_in(self, lease):
        """Read one existing repository variable through its authorized lease."""
        token = self._token(lease)
        if lease.app.role not in ('writer', 'metadata_reader'):
            raise EffectError('Token role cannot read repository opt-in')

        def get(path):
            if self._authority.verify_lease(lease) is not True:
                raise EffectError('Fixture token lease is unavailable')
            status, data = self._transport.request(Request('GET', path, None, 200), token)
            if status != 200:
                raise EffectError('Fixture repository read failed')
            payload = json.loads(data)
            if type(payload) is not dict:
                raise EffectError('Invalid fixture repository reply')
            return payload

        name = f'{self._repo.owner}/{self._repo.name}'
        prefix = f'/repos/{name}'
        try:
            repository = get(prefix)
            if (not _positive(repository.get('id')) or repository['id'] != self._repo.repository_id
                    or type(repository.get('full_name')) is not str
                    or repository['full_name'].casefold() != name.casefold()):
                raise EffectError('Repository identity differs from fixture')
            variable = get(f'{prefix}/actions/variables/{self._repo.variable}')
            if variable.get('name') != self._repo.variable or variable.get('value') not in ('true', 'false'):
                raise EffectError('Repository opt-in is missing or invalid')
            return variable['value']
        except Exception:
            raise EffectError('Fixture repository opt-in unavailable') from None

    def revoke(self, lease, effect_id):
        token = self._token(lease)
        self._leases.pop(lease.mint_effect_id, None)
        return self._send(lease.reservation, effect_id, 'token_revoke', lease.app, _REVOKE, token,
                          mint_effect_id=lease.mint_effect_id, validate=_empty_response)

    def write(self, lease, effect_id, target):
        """Reject the bound fixture deployment or update its opt-in variable."""
        token = self._token(lease)
        kind, request = _write_request(self._repo, lease.app, target)
        return self._send(lease.reservation, effect_id, kind, lease.app, request, token,
                          target=target, mint_effect_id=lease.mint_effect_id,
                          validate=_empty_response)


def _empty_response(data):
    if data:
        raise EffectError('Expected an empty GitHub response')
