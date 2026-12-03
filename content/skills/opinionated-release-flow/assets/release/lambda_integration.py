"""Run a pinned, nonsecret Lambda suite and retain the exact observations.

The supplied AWS client, network timeouts, fixture ownership, test definitions,
response pins and configuration verifier are host trust boundaries. This does
not authenticate the client, exclude other writers, establish the executed
workflow graph, sign evidence, or provide durable anti-rollback history. The
request and response hashes are retained: use only reviewed, nonsecret test
requests and responses. Caller-owned clients, callbacks, and case objects can remain
reachable from traceback frames.
No release App key is needed.
"""
from dataclasses import dataclass
import hashlib
import json
import re
import time

import lambda_target
import target_history


class IntegrationDenied(ValueError):
    """The pinned suite or its target observation could not be verified."""


@dataclass(frozen=True)
class Case:
    name: str
    payload: bytes
    request_sha256: str
    response_sha256: str


@dataclass(frozen=True)
class SuiteEvidence:
    observation: lambda_target.TargetObservation
    observation_bytes: bytes
    integration_bytes: bytes


_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}\Z')
_DIGEST = re.compile(r'[a-f0-9]{64}\Z')
_MAX_CASE_BYTES = 65536
_MAX_SUITE_BYTES = 1024 * 1024
_MAX_SECONDS = 60


def _require(condition):
    if not condition:
        raise IntegrationDenied('Lambda integration denied')


def _validate_cases(cases):
    _require(type(cases) is tuple and 1 <= len(cases) <= 100)
    for case in cases:
        _require(type(case) is Case and type(case.name) is str and _NAME.fullmatch(case.name)
                 and type(case.payload) is bytes and len(case.payload) <= _MAX_CASE_BYTES
                 and type(case.request_sha256) is str and _DIGEST.fullmatch(case.request_sha256)
                 and hashlib.sha256(case.payload).hexdigest() == case.request_sha256
                 and type(case.response_sha256) is str and _DIGEST.fullmatch(case.response_sha256))
    names = tuple(case.name for case in cases)
    _require(names == tuple(sorted(set(names)))
             and sum(len(case.payload) for case in cases) <= _MAX_SUITE_BYTES)


def observe_suite(policy, client, cases, *, verify_configuration):
    """Invoke each pinned case once between the target's two AWS observations.

    Return the observed target and canonical history-schema bytes from those
    same calls. A response must be a reviewed nonsecret byte sequence whose
    SHA-256 is pinned in the case; the adapter emits both request and response
    digests, never payloads or responses. A suite timeout is checked between operations, but cannot
    interrupt an already-blocked SDK request: configure bounded SDK connect and
    read timeouts and retries independently. Results alone do not authenticate
    source provenance, suite honesty, witness custody or historical retention.
    """
    try:
        _validate_cases(cases)
        _require(callable(verify_configuration) and callable(getattr(client, 'invoke', None)))
        deadline = time.monotonic() + _MAX_SECONDS
        results = []
        total = sum(len(case.payload) for case in cases)

        def integrate(alias_arn, version):
            nonlocal total
            _require(not results)
            for case in cases:
                _require(time.monotonic() < deadline)
                response = client.invoke(FunctionName=alias_arn, InvocationType='RequestResponse',
                                         Payload=case.payload)
                stream = response.get('Payload') if type(response) is dict else None
                try:
                    _require(time.monotonic() < deadline and type(response) is dict
                             and type(response.get('StatusCode')) is int and response['StatusCode'] == 200
                             and 'FunctionError' not in response
                             and response.get('ExecutedVersion') == version
                             and callable(getattr(stream, 'read', None))
                             and callable(getattr(stream, 'close', None)))
                    digest = hashlib.sha256()
                    size = 0
                    while True:
                        _require(time.monotonic() < deadline)
                        chunk = stream.read(min(16384, _MAX_CASE_BYTES - size + 1))
                        _require(time.monotonic() < deadline and type(chunk) is bytes)
                        if not chunk:
                            break
                        size += len(chunk)
                        total += len(chunk)
                        _require(size <= _MAX_CASE_BYTES and total <= _MAX_SUITE_BYTES)
                        digest.update(chunk)
                    _require(digest.hexdigest() == case.response_sha256)
                    results.append({'name': case.name, 'result': 'success',
                                    'executed_version': version, 'request_sha256': case.request_sha256,
                                    'response_sha256': digest.hexdigest()})
                finally:
                    if callable(getattr(stream, 'close', None)):
                        stream.close()
            _require(len(results) == len(cases) and time.monotonic() < deadline)
            return lambda_target.IntegrationResult(True, tuple(version for _ in results))

        observed = lambda_target.observe_stage_target(policy, client, integrate,
                                                       verify_configuration=verify_configuration)
        _require(time.monotonic() < deadline and len(results) == len(cases)
                 and observed.invocation_count == len(cases))
        observation = target_history.observation_bytes(policy, observed)
        suite = json.dumps({'schema': 'repo-init.target-integration.v2',
                            'observation_digest': 'sha256:' + hashlib.sha256(observation).hexdigest(),
                            'cases': results}, sort_keys=True, separators=(',', ':'),
                           ensure_ascii=True, allow_nan=False).encode('ascii')
        _require(len(suite) <= 131072)
        return SuiteEvidence(observed, observation, suite)
    except Exception:
        pass
    # Drop the caught SDK or callback exception before raising. An unrelated
    # exception active in the caller may still become Python's ambient context.
    raise IntegrationDenied('Lambda integration unavailable')
