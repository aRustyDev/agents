"""Historical Lambda evidence primitives; this module is not an authority.

The host must protect its observation and signing service, integration suite,
key, policy, and immutable anti-rollback history independently of deployers.
No storage, writer exclusion, source-to-bundle provenance, or release admission
is implemented here. H must be durably acknowledged before S replaces its alias.
"""
import base64
from dataclasses import asdict, dataclass
import hashlib
import json
import re

import job_witness
import lambda_target
import receipt


class HistoryDenied(ValueError):
    """History or one of its independent controls is unavailable."""


@dataclass(frozen=True)
class Pins:
    """Independently configured exact receipt and target/suite identity.

    ``expected_tests`` contains ordered ``(name, request SHA-256, response
    SHA-256)`` tuples for independently reviewed, nonsecret cases. These pins
    must not be taken from the receipt or retained integration evidence.
    """
    receipt_digest: str
    repository_id: int
    pull_request: int
    mode: str
    source_sha: str
    stage_workflow_id: int
    stage_run_id: int
    stage_attempt: int
    stage_job_id: int
    stage_check_run_id: int
    target: str
    target_version: str
    alias_revision: str
    configuration_revision: str
    bundle_sha256: str
    expected_tests: tuple


@dataclass(frozen=True)
class HistoryRecord:
    envelope: bytes
    observation: bytes
    integration: bytes


_MAX = 131072
_HEX = re.compile(r'[0-9a-f]{64}\Z')
_DIGEST = re.compile(r'sha256:[0-9a-f]{64}\Z')
_REV = re.compile(r'[A-Za-z0-9_-]{1,128}\Z')
_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}\Z')
_VERSION = re.compile(r'[1-9][0-9]{0,19}\Z')


def _require(ok):
    if not ok:
        raise HistoryDenied('Historical target evidence denied')


def _canonical(value):
    try:
        data = json.dumps(value, sort_keys=True, separators=(',', ':'),
                          ensure_ascii=True, allow_nan=False).encode('ascii')
        _require(0 < len(data) <= _MAX)
        return data
    except (TypeError, ValueError, UnicodeError, RecursionError):
        raise HistoryDenied('Invalid historical evidence') from None


def _unique(pairs):
    result = {}
    for key, value in pairs:
        _require(key not in result)
        result[key] = value
    return result


def _parse(data):
    _require(type(data) is bytes and 0 < len(data) <= _MAX)
    try:
        value = json.loads(data.decode('ascii'), object_pairs_hook=_unique,
                           parse_constant=lambda _: _require(False))
        _require(type(value) is dict and _canonical(value) == data)
        return value
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise HistoryDenied('Invalid historical evidence') from None


def _hash(data):
    return 'sha256:' + hashlib.sha256(data).hexdigest()


def _validate_pins(pins):
    _require(type(pins) is Pins)
    for field in ('repository_id', 'pull_request', 'stage_workflow_id', 'stage_run_id',
                  'stage_attempt', 'stage_job_id', 'stage_check_run_id'):
        value = getattr(pins, field)
        _require(type(value) is int and 0 < value <= receipt.MAX_ID)
    _require(type(pins.receipt_digest) is str and _DIGEST.fullmatch(pins.receipt_digest)
             and pins.mode in ('candidate', 'squash')
             and type(pins.source_sha) is str and re.fullmatch(r'[a-f0-9]{40}', pins.source_sha)
             and type(pins.target) is str and 0 < len(pins.target) <= 512
             and all(32 < ord(c) < 127 for c in pins.target)
             and type(pins.target_version) is str and _VERSION.fullmatch(pins.target_version)
             and type(pins.alias_revision) is str and _REV.fullmatch(pins.alias_revision)
             and type(pins.configuration_revision) is str and _REV.fullmatch(pins.configuration_revision)
             and type(pins.bundle_sha256) is str and _HEX.fullmatch(pins.bundle_sha256)
             and type(pins.expected_tests) is tuple and 0 < len(pins.expected_tests) <= 100
             and all(type(test) is tuple and len(test) == 3
                     and type(test[0]) is str and _NAME.fullmatch(test[0])
                     and type(test[1]) is str and _HEX.fullmatch(test[1])
                     and type(test[2]) is str and _HEX.fullmatch(test[2])
                     for test in pins.expected_tests))
    names = tuple(test[0] for test in pins.expected_tests)
    _require(names == tuple(sorted(set(names))))


def observation_bytes(policy, observation):
    """Serialize the observed Lambda identity, never claim a source SHA.

    This does not authenticate the observation. The caller must have performed
    `observe_stage_target` using independently controlled clients and suite.
    """
    try:
        lambda_target._validate_policy(policy)
        _require(type(observation) is lambda_target.TargetObservation
                 and observation.function_arn == policy.function_arn
                 and observation.alias_arn == policy.function_arn + ':' + policy.alias
                 and observation.version == policy.version
                 and observation.bundle_sha256 == policy.bundle_sha256
                 and type(observation.alias_revision_id) is str and _REV.fullmatch(observation.alias_revision_id)
                 and type(observation.configuration_revision_id) is str and _REV.fullmatch(observation.configuration_revision_id)
                 and type(observation.invocation_count) is int and 0 < observation.invocation_count <= 10000
                 and (observation.runtime_version_arn is None or
                      (type(observation.runtime_version_arn) is str and
                       0 < len(observation.runtime_version_arn) <= 2048 and
                       observation.runtime_version_arn.startswith('arn:') and
                       all(32 < ord(c) < 127 for c in observation.runtime_version_arn))))
        return _canonical({'schema': 'repo-init.lambda-target-observation.v1', **asdict(observation)})
    except Exception:
        pass
    raise HistoryDenied('Lambda observation unavailable')


def _validate(raw_receipt, record, pins):
    _validate_pins(pins)
    _require(type(record) is HistoryRecord and _hash(raw_receipt) == pins.receipt_digest)
    value = receipt.parse_receipt(raw_receipt)
    for field in ('repository_id', 'pull_request', 'mode', 'source_sha', 'stage_workflow_id',
                  'stage_run_id', 'stage_attempt', 'stage_job_id', 'stage_check_run_id',
                  'target', 'target_version', 'bundle_sha256'):
        _require(type(value[field]) is type(getattr(pins, field)) and value[field] == getattr(pins, field))
    _require(value['serving_revision'] == pins.source_sha
             and value['target_observation_digest'] == _hash(record.observation)
             and value['integration_evidence_digest'] == _hash(record.integration))
    observation = _parse(record.observation)
    fields = {'schema', 'function_arn', 'alias_arn', 'alias_revision_id', 'version',
              'bundle_sha256', 'invocation_count', 'configuration_revision_id', 'runtime_version_arn'}
    _require(set(observation) == fields and observation['schema'] == 'repo-init.lambda-target-observation.v1'
             and type(observation['function_arn']) is str
             and observation['alias_arn'] == pins.target
             and observation['alias_arn'].startswith(observation['function_arn'] + ':')
             and observation['version'] == pins.target_version
             and observation['alias_revision_id'] == pins.alias_revision
             and observation['configuration_revision_id'] == pins.configuration_revision
             and observation['bundle_sha256'] == pins.bundle_sha256
             and type(observation['invocation_count']) is int and 0 < observation['invocation_count'] <= 10000
             and (observation['runtime_version_arn'] is None or
                  (type(observation['runtime_version_arn']) is str and
                   observation['runtime_version_arn'].startswith('arn:') and
                   len(observation['runtime_version_arn']) <= 2048 and
                   all(32 < ord(c) < 127 for c in observation['runtime_version_arn']))))
    alias = observation['alias_arn'][len(observation['function_arn']) + 1:]
    lambda_target._validate_policy(lambda_target.TargetPolicy(
        observation['function_arn'], alias, pins.target_version, pins.bundle_sha256))
    suite = _parse(record.integration)
    _require(set(suite) == {'schema', 'observation_digest', 'cases'}
             and suite['schema'] == 'repo-init.target-integration.v2'
             and suite['observation_digest'] == _hash(record.observation)
             and type(suite['cases']) is list and len(suite['cases']) == len(pins.expected_tests)
             and observation['invocation_count'] == len(suite['cases']))
    for case, (name, request_digest, response_digest) in zip(suite['cases'], pins.expected_tests):
        _require(type(case) is dict and set(case) == {'name', 'result', 'executed_version', 'request_sha256', 'response_sha256'}
                 and case['name'] == name and case['result'] == 'success'
                 and case['executed_version'] == pins.target_version
                 and type(case['request_sha256']) is str and case['request_sha256'] == request_digest
                 and type(case['response_sha256']) is str and case['response_sha256'] == response_digest)
    return {'schema': 'repo-init.target-history.v2', 'pins': asdict(pins),
            'receipt_digest': _hash(raw_receipt), 'observation_digest': _hash(record.observation),
            'integration_digest': _hash(record.integration)}


def sign_record(raw_receipt, observation, integration, pins, signer, *, verify_observation, verify_integration):
    """Create a private signature only after independent observation and suite checks.

    Controls receive `(pins, raw_receipt, observation, integration)` and must
    return literal True. Signing is not durable acknowledgement or admission.
    The caller must persist and independently acknowledge H before deploying S.
    """
    try:
        _require(all(callable(control) for control in (signer, verify_observation, verify_integration)))
        record = HistoryRecord(b'', observation, integration)
        payload = _validate(raw_receipt, record, pins)
        args = (pins, raw_receipt, observation, integration)
        _require(verify_observation(*args) is True and verify_integration(*args) is True)
        signature = signer(_canonical(payload))
        _require(type(signature) is bytes and len(signature) == 64)
        return _canonical({'payload': payload, 'signature': base64.b64encode(signature).decode('ascii')})
    except Exception:
        pass
    raise HistoryDenied('Historical target signing denied')


class HistoryVerifier:
    """Callable suitable for `verify_target` on stage/pair verifiers.

    Pins, key and lookup are host configuration, not receipt-selected trust.
    `load_record(receipt_digest)` returns exactly one HistoryRecord. Independently
    protected `verify_history(pins, raw_receipt, record)` must authenticate
    storage, custody, immutable retention, freshness/anti-rollback continuity,
    exact attempt, observation and complete honest suite, and H-before-S order.
    A callback returning True is only an interface, not proof of independence.
    Separate provenance must bind source SHA to the observed ZIP digest.
    The evidence contract requires exactly one version-confirmed invocation
    per pinned named case. A separate trusted suite adapter must capture the
    case names and request/response digests; `IntegrationResult` alone cannot
    do so. The host independently pins every named case's request and expected
    response digest. The v2 schema rejects v1/name-only evidence: fresh v2
    evidence and signatures are required, not a rewrite of a signed v1 record.
    """
    def __init__(self, pins, public_key, *, key_sha256, load_record, verify_history,
                 openssl='/usr/bin/openssl'):
        try:
            _require(type(pins) is tuple and 1 <= len(pins) <= 2
                     and callable(load_record) and callable(verify_history))
            for item in pins:
                _validate_pins(item)
            _require(len({item.receipt_digest for item in pins}) == len(pins)
                     and len({item.mode for item in pins}) == len(pins))
            self.pins = {item.receipt_digest: item for item in pins}
            self.der = job_witness._pinned_public_der(openssl, public_key, key_sha256)
            self.openssl, self.load_record, self.verify_history = openssl, load_record, verify_history
            return
        except Exception:
            pass
        raise HistoryDenied('History verifier configuration denied')

    def __call__(self, raw_receipt):
        try:
            _require(type(raw_receipt) is bytes and 0 < len(raw_receipt) <= _MAX)
            digest = _hash(raw_receipt)
            _require(digest in self.pins)
            pins = self.pins[digest]
            record = self.load_record(digest)
            payload = _validate(raw_receipt, record, pins)
            envelope = _parse(record.envelope)
            _require(set(envelope) == {'payload', 'signature'}
                     and _canonical(envelope['payload']) == _canonical(payload)
                     and type(envelope['signature']) is str and len(envelope['signature']) == 88)
            signature = base64.b64decode(envelope['signature'], validate=True)
            _require(len(signature) == 64 and base64.b64encode(signature).decode('ascii') == envelope['signature'])
            job_witness._verify_signature(self.openssl, self.der, _canonical(payload), signature)
            _require(self.verify_history(pins, raw_receipt, record) is True)
            return True
        except Exception:
            pass
        raise HistoryDenied('Historical target verification denied')
