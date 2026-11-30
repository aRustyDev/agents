"""Offline target-to-request descriptions; live dispatch is hard-disabled.

No method in this module calls GitHub or accepts a GitHub client. An inert
description does not authorize an operation, prove GitHub attempt binding, or
establish any admission, authorization-change, or operation-verifier fence.
"""
from dataclasses import dataclass, replace
import re

import experimental_checkpoint as checkpoint
import experimental_checkpoint_lock as checkpoint_lock


class BindingError(RuntimeError):
    """A target is invalid or live dispatch is disabled."""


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


def describe(repo, target):
    """Return inert request fields derived from an exact target; send nothing."""
    try:
        repo = _repository(repo)
        checkpoint._validate_target(target)
        if target.kind not in ('callback', 'repository_variable') or target.repository_id != repo.repository_id:
            raise BindingError('Unsupported target')
        expected = repo.environment if target.kind == 'callback' else repo.variable
        if target.resource != expected:
            raise BindingError('Target resource differs from pinned resource')
        prefix = f'/repos/{repo.owner}/{repo.name}'
        if target.kind == 'callback':
            return {'method': 'POST', 'path': f'{prefix}/actions/runs/{target.run_id}/deployment_protection_rule',
                    'body': {'environment_name': target.resource,
                             'state': 'approved' if target.action == 'approve' else 'rejected'}}
        return {'method': 'PATCH', 'path': f'{prefix}/actions/variables/{target.resource}',
                'body': {'value': 'true' if target.action == 'set_true' else 'false'}}
    except Exception:
        raise BindingError('Target description unavailable') from None


class BoundDispatcher:
    """Reserved interface; live effects are denied pending qualified controls."""

    def __init__(self, control, repo):
        if type(control) is not checkpoint_lock.SerializedCheckpoint:
            raise BindingError('Invalid checkpoint controller')
        self._repo = replace(_repository(repo))
        if self._repo.repository_id != control._checkpoint._repository_id:
            raise BindingError('Repository mismatch')
        self._control = control

    def execute(self, target):
        """Deny before journal access or any external effect."""
        raise BindingError('GitHub effects are not enabled')
