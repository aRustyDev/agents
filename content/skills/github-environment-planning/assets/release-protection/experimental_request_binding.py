"""Target-derived GitHub requests for the experimental checkpoint only.

This module is unwired and does not qualify an admission or authorization
fence. The controller, checkpoint, credentials, client transport and external
controls must be trusted. GitHub's callback API does not carry an attempt,
deployment or protected-job ID: recording those values is not attempt binding.
An authorization fence must exclude every other relevant writer across the
variable read and write; a read followed by PATCH is not an atomic compare and
swap. No release App private key is read or handled by this component.
"""
from dataclasses import dataclass, replace
import re

import experimental_checkpoint as checkpoint
import experimental_checkpoint_lock as checkpoint_lock


class BindingError(RuntimeError):
    """A target or request cannot be bound to the pinned repository."""


@dataclass(frozen=True)
class Repository:
    repository_id: int
    owner: str
    name: str
    environment: str
    variable: str


def _repository(repo):
    if (type(repo) is not Repository or type(repo.repository_id) is not int
            or not 0 < repo.repository_id < 2**63):
        raise BindingError('Invalid pinned repository')
    for part in (repo.owner, repo.name):
        if (type(part) is not str or part in ('.', '..')
                or not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}', part)):
            raise BindingError('Invalid pinned repository')
    if (type(repo.environment) is not str or not re.fullmatch(r'[A-Za-z0-9_. -]{1,100}', repo.environment)
            or type(repo.variable) is not str or not re.fullmatch(r'[A-Z][A-Z0-9_]{0,99}', repo.variable)):
        raise BindingError('Invalid pinned operation resources')
    return repo


def _prefix(repo):
    return f'/repos/{repo.owner}/{repo.name}'


def _verify_repository(client, repo):
    value = client.get(_prefix(repo))
    if (type(value) is not dict or type(value.get('id')) is not int
            or value['id'] != repo.repository_id or type(value.get('full_name')) is not str
            or value['full_name'].lower() != f'{repo.owner}/{repo.name}'.lower()):
        raise BindingError('Pinned repository identity changed')


def _send_target(client, repo, target):
    """Construct and send only the operation named by the reserved target.

    The supplied client must be an authenticated, pinned GitHub API transport
    that disallows redirects and requires HTTP 204 for the write methods. A
    malicious or incorrect transport can ignore these paths and is not detected
    here. This helper provides no policy checks or authority by itself.
    """
    _verify_repository(client, repo)
    prefix = _prefix(repo)
    if target.kind == 'callback':
        path = f'{prefix}/actions/runs/{target.run_id}/deployment_protection_rule'
        state = 'approved' if target.action == 'approve' else 'rejected'
        client.post(path, {'environment_name': target.resource, 'state': state})
        return
    path = f'{prefix}/actions/variables/{target.resource}'
    previous = client.get(path)
    if (type(previous) is not dict or previous.get('name') != target.resource
            or previous.get('value') != target.before):
        raise BindingError('Repository variable before-state changed')
    new_value = 'true' if target.action == 'set_true' else 'false'
    client.patch_variable(path, {'value': new_value})
    _verify_repository(client, repo)
    current = client.get(path)
    if (type(current) is not dict or current.get('name') != target.resource
            or current.get('value') != new_value):
        raise BindingError('Repository variable outcome is uncertain')


class BoundDispatcher:
    """Reserve an exact target then derive the API request from that target.

    Caller-provided URLs, methods, bodies and action callables are never used.
    This prototype is not wired into the host: a qualified caller must hold
    independent admission and authorization fences and verify all evidence.
    A success or failure retains the checkpoint intent for reconciliation.
    """

    def __init__(self, control, repo, client):
        if type(control) is not checkpoint_lock.SerializedCheckpoint:
            raise BindingError('Invalid checkpoint controller')
        self._control = control
        self._repo = replace(_repository(repo))
        self._client = client

    def execute(self, target):
        try:
            checkpoint._validate_target(target)
        except Exception:
            raise BindingError('Invalid target') from None
        if target.kind not in ('callback', 'repository_variable'):
            raise BindingError('Unsupported GitHub operation')
        if target.repository_id != self._repo.repository_id:
            raise BindingError('Target repository differs from pinned repository')
        expected = self._repo.environment if target.kind == 'callback' else self._repo.variable
        if target.resource != expected:
            raise BindingError('Target resource differs from pinned resource')
        # Capture a distinct immutable value; the same copy is persisted
        # in the intent and used to derive the request in its action.
        bound = replace(target)
        try:
            return self._control.run(bound, lambda: _send_target(self._client, self._repo, bound))
        except Exception:
            # Provider exceptions may contain credentials or request contents.
            raise BindingError('Operation unavailable; investigate checkpoint') from None
