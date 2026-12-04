"""Deny-only-recovery journal service core; not an IAM verifier or a server.

An independently trusted ingress must authenticate and authorize the AWS IAM
principal and construct ServerPrincipal from that verified server-side context,
never from the request JSON. This module does not implement API Gateway, IAM,
network authentication, TLS, or administration. The journal and its exclusive
service identity must be independently protected against raw writes, rollback,
replacement, unauthorized settlement, and stale or replayed responses.

Only current-head and complete-history reads and a conditional reservation are exposed. The service
constructs the replacement intent and its random operation ID itself. It never
exposes journal bytes or a generic append and denies every recovery request:
there is no qualified verifier. An ambiguous reply may have committed an intent;
clients must not execute an effect or automatically retry when uncertain.
An allowlisted target is not evidence that a workflow or effect is authorized.
This component is experimental and is not wired into the host.
"""
from dataclasses import dataclass
import json
import re
import secrets

import experimental_blob_authority as blob
import experimental_checkpoint as checkpoint
import experimental_history_authority as history


class ServiceDenied(Exception):
    """The request is unauthorized, invalid, or its outcome is uncertain."""


@dataclass(frozen=True)
class ServerPrincipal:
    """Identity injected by trusted ingress after independent authentication.

    Constructing this value does not verify an IAM signature. It must never be
    constructed from caller-controlled request fields or untrusted headers.
    """
    identity: str


def _names(values):
    if (type(values) is not frozenset or not values or any(
        type(value) is not str or not re.fullmatch(r'[A-Za-z0-9:+=,.@/_-]{1,256}', value)
        for value in values
    )):
        raise ServiceDenied('Invalid service trust configuration')
    return values


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate field')
        result[key] = value
    return result


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True,
                      allow_nan=False).encode('ascii')


def _record(value):
    if type(value) is not dict:
        raise ServiceDenied('Invalid request')
    return blob._decode(_json(value))


def _target(value):
    if (type(value) is not dict or set(value) !=
            {'kind', 'repository_id', 'resource', 'action', 'run_id', 'attempt', 'deployment_id',
             'protected_job_id', 'before'}):
        raise ServiceDenied('Invalid request')
    target = checkpoint.Target(**value)
    checkpoint._validate_target(target)
    return target


class DenyRecoveryJournalService:
    """Enforce limited operations around one pinned history authority.

    A conforming trusted ingress maps authenticated IAM identities to the
    configured exact identity strings and passes request bytes separately. It
    must enforce access to the service as well as protect direct journal access.
    Caller identity, authorizer context or role claims in JSON are never used.
    """
    def __init__(self, authority, *, domain, repository_id, readers, reservers,
                 allowed_environments, allowed_variables):
        if (type(authority) is not history.HistoryAuthority
                or type(domain) is not str or not re.fullmatch(r'[0-9a-f]{64}', domain)
                or type(repository_id) is not int or not 0 < repository_id < 2**63
                or authority._domain != domain or authority._repository_id != repository_id):
            raise ServiceDenied('Invalid service trust configuration')
        self._readers, self._reservers = _names(readers), _names(reservers)
        if not self._reservers <= self._readers:
            raise ServiceDenied('Reservers must also be able to read')
        if (type(allowed_environments) is not frozenset or type(allowed_variables) is not frozenset
                or any(type(value) is not str or not re.fullmatch(r'[A-Za-z0-9_. -]{1,100}', value)
                       for value in allowed_environments)
                or any(type(value) is not str or not re.fullmatch(r'[A-Z][A-Z0-9_]{0,99}', value)
                       for value in allowed_variables)):
            raise ServiceDenied('Invalid allowed resources')
        self._authority, self._domain, self._repository_id = authority, domain, repository_id
        self._environments, self._variables = allowed_environments, allowed_variables

    def dispatch(self, principal, request):
        """Return canonical nonsecret JSON bytes or raise a sanitized error."""
        try:
            if (type(principal) is not ServerPrincipal or principal.identity not in self._readers
                    or type(request) is not bytes or not 0 < len(request) <= 8192):
                raise ServiceDenied('Request denied')
            obj = json.loads(request, object_pairs_hook=_unique,
                             parse_constant=lambda _: (_ for _ in ()).throw(ValueError('invalid constant')))
            if type(obj) is not dict or _json(obj) != request:
                raise ServiceDenied('Request denied')
            operation = obj.get('operation')
            if operation == 'read' and set(obj) == {'operation'}:
                record = self._authority.read()
                return _json({'record': json.loads(blob._encode(record))})
            if operation == 'history' and set(obj) == {'operation'}:
                _, records, recoveries, _ = self._authority._history()
                entries = [{'record': json.loads(blob._encode(record)), 'recovery': recovery}
                           for record, recovery in zip(records, recoveries)]
                response = _json({'entries': entries})
                if len(response) > 1024 * 1024:
                    raise ServiceDenied('History response exceeds configured bound')
                return response
            if (operation != 'reserve' or set(obj) != {'operation', 'expected', 'target'}
                    or principal.identity not in self._reservers):
                raise ServiceDenied('Request denied')
            expected, target = _record(obj['expected']), _target(obj['target'])
            if (expected.domain != self._domain or expected.phase != 'settled'
                    or target.repository_id != self._repository_id
                    or (target.kind == 'callback' and target.resource not in self._environments)
                    or (target.kind == 'repository_variable' and target.resource not in self._variables)):
                raise ServiceDenied('Request denied')
            intent = checkpoint.Record(self._domain, expected.generation + 1, 'intent', expected.digest,
                                       secrets.token_hex(16), target)
            if self._authority.compare_and_swap(expected, intent) is not True:
                return _json({'reserved': False})
            return _json({'reserved': True, 'record': json.loads(blob._encode(intent))})
        except Exception:
            # Includes provider errors and indeterminate append responses. Do
            # not expose exception strings, credentials, or request contents.
            raise ServiceDenied('Request denied or outcome uncertain') from None
