"""One-shot GitHub effects under a durable, fixture-only reservation."""

from __future__ import annotations

import hashlib
import http.client
import json
import re
import secrets
import ssl
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from typing import Protocol

import experimental_checkpoint as checkpoint
import experimental_request_binding as binding
import graph_github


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
        path, separator, query = request.path.partition('?')
        if (request.method not in ('GET', 'POST', 'PATCH', 'DELETE')
                or not re.fullmatch(r'/[A-Za-z0-9_./-]+', path)
                or any(part in ('', '.', '..') for part in path[1:].split('/'))
                or (separator and (request.method != 'GET' or not re.fullmatch(
                    r'(?:per_page=100&page=[1-9][0-9]{0,2}|ref=[0-9a-f]{40})', query)))):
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

    def __init__(self, repository, apps, authority: Authority, *, transport=None,
                 drop_opt_in_response_for_operation=None):
        self._repo = binding._repository(repository)
        self._apps = tuple(apps)
        if (len(self._apps) != len(_GRANTS)
                or any(type(app) is not App or not _positive(app.app_id)
                       or not _positive(app.installation_id) or app.role not in _GRANTS for app in self._apps)
                or {app.role for app in self._apps} != _GRANTS.keys()
                or len({app.app_id for app in self._apps}) != len(_GRANTS)
                or len({app.installation_id for app in self._apps}) != len(_GRANTS)):
            raise EffectError('Distinct fixture Apps and installations are required')
        if drop_opt_in_response_for_operation is not None and (
                type(drop_opt_in_response_for_operation) is not str
                or not re.fullmatch(r'[A-Za-z0-9_-]{16,128}', drop_opt_in_response_for_operation)):
            raise EffectError('Invalid qualification operation')
        self._drop_opt_in_response_for_operation = drop_opt_in_response_for_operation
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
            # Qualification only. Keep the started effect durable after the
            # exact disposable write succeeded but before observing its reply.
            if kind == 'variable_patch' and reservation.operation_id == self._drop_opt_in_response_for_operation:
                raise EffectError('Qualification discarded the opt-in response')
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

    @contextmanager
    def graph_reader(self, reservation, app_jwt, workflow_path, *, max_jobs=10000):
        """Yield a run-bound reader; retain credentials only inside the broker."""
        app = next(app for app in self._apps if app.role == 'graph_reader')
        reader = _BrokerGraphReader(self, reservation, workflow_path, max_jobs)
        lease = self.mint(reservation, secrets.token_hex(16), app, app_jwt)
        reader._lease = lease
        try:
            reader._check()
            yield reader
        finally:
            try:
                self.revoke(lease, secrets.token_hex(16))
            finally:
                reader._lease = None

    def list_attempt_jobs(self, lease, run_id, attempt, *, max_jobs=10000):
        """List the active run under an existing policy App lease."""
        if type(lease) is not Lease or lease.app.role != 'policy':
            raise EffectError('Policy lease required')
        reader = _BrokerGraphReader(self, lease.reservation, '.github/workflows/placeholder.yml', max_jobs)
        reader._lease = lease
        return reader.list_jobs(run_id, attempt)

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


class _BrokerGraphReader(graph_github.GitHubGraphReader):
    """Reuse graph parsing while all transport and credentials remain broker-owned."""

    def __init__(self, broker, reservation, workflow_path, max_jobs):
        if (type(workflow_path) is not str or
                not re.fullmatch(r'\.github/workflows/[A-Za-z0-9_.-]+\.ya?ml', workflow_path)):
            raise EffectError('Invalid pinned workflow')
        if type(max_jobs) is not int or not 1 <= max_jobs <= graph_github.PAGE_SIZE * graph_github.MAX_PAGES:
            raise EffectError('Invalid graph job limit')
        self._job_limit = max_jobs
        self._broker, self._reservation, self._workflow_path = broker, reservation, workflow_path
        self._lease = None

    @property
    def max_jobs(self):
        return self._job_limit

    def _repository(self):
        repository = self._get('')
        if (type(repository) is not dict or type(repository.get('id')) is not int
                or repository['id'] != self._broker._repo.repository_id):
            raise EffectError('Repository identity differs from fixture')

    def _check(self):
        if self._lease is None or self._broker._authority.verify_lease(self._lease) is not True:
            raise EffectError('Graph lease unavailable')
        _, _, current, slot, projection, _, _ = self._broker._authority._shared_state()
        if (slot != 'release' or current is None or projection.active is None
                or current['request_id'] != self._reservation.operation_id
                or current['expected_revision'] != self._reservation.generation):
            raise EffectError('Graph reservation unavailable')
        return projection.active

    def _get(self, path, params=None):
        key = self._check()
        jobs_path = f'/actions/runs/{key.run_id}/attempts/{key.attempt}/jobs'
        workflow_path = '/contents/' + self._workflow_path
        if (path == '' and params is not None or path == jobs_path and (not params or set(params) != {'per_page', 'page'})
                or path == workflow_path and (not params or set(params) != {'ref'})
                or path not in ('', jobs_path, workflow_path)
                or path == workflow_path and self._lease.app.role != 'graph_reader'):
            raise EffectError('Graph path denied')
        suffix = ''
        if params:
            if set(params) == {'per_page', 'page'} and params['per_page'] == 100 and type(params['page']) is int and 1 <= params['page'] <= 100:
                suffix = f'?per_page=100&page={params["page"]}'
            elif set(params) == {'ref'} and type(params['ref']) is str and re.fullmatch(r'[0-9a-f]{40}', params['ref']):
                suffix = '?ref=' + params['ref']
            else:
                raise EffectError('Graph query denied')
        try:
            token = self._broker._token(self._lease)
            repo = self._broker._repo
            prefix = f'/repos/{repo.owner}/{repo.name}'
            status, data = self._broker._transport.request(Request('GET', prefix + path + suffix, None, 200), token)
            if type(status) is not int or status != 200 or type(data) is not bytes or len(data) > graph_github.MAX_JSON:
                raise EffectError('Graph read failed')
            self._check()
            return json.loads(data)
        except Exception:
            raise EffectError('Graph read unavailable') from None

    def list_jobs(self, run_id, attempt):
        key = self._check()
        if (type(run_id) is not int or type(attempt) is not int
                or (run_id, attempt) != (key.run_id, key.attempt)):
            raise EffectError('Graph run differs from reservation')
        return super().list_jobs(run_id, attempt)

    def read_workflow(self, path, sha):
        if path != self._workflow_path:
            raise EffectError('Workflow differs from pin')
        return super().read_workflow(path, sha)
