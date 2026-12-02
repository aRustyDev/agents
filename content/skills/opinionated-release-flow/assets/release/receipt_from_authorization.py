"""Build an unsigned receipt from exact stage authorization and verified inputs.

All four verification callbacks are separately trusted host integrations. This
module does not authenticate a stage job, serving state, integration result,
producer provenance, or signer; it never signs and cannot authorize release.
"""

from dataclasses import dataclass
import hashlib
import json
import re

import receipt


MAX_AUTH_BYTES = 65536
MAX_OBSERVATION_BYTES = 1024 * 1024

_COMMON = frozenset({
    'authorized', 'identity_schema', 'repository_id', 'pull_request', 'mode',
    'source_sha', 'artifact_id', 'archive_sha256', 'producer_workflow',
    'producer_run_id', 'producer_attempt', 'producer_workflow_id',
    'producer_job_id', 'producer_check_run_id', 'producer_run_sha',
    'producer_workflow_sha', 'release_notes_digest', 'base_repository_id',
    'head_repository_id', 'base_ref', 'head_ref', 'final_head_sha',
    'release_version', 'target', 'attestation_digest', 'bundle_path',
    'bundle_sha256', 'inventory_digest', 'release_packages', 'asset_inventory',
})
_SQUASH = frozenset({
    'triggering_push_run_id', 'triggering_push_attempt',
    'triggering_push_before_sha', 'triggering_push_sha',
})
_IDS = frozenset({
    'repository_id', 'pull_request', 'artifact_id', 'producer_run_id',
    'producer_attempt', 'producer_workflow_id', 'producer_job_id',
    'producer_check_run_id', 'base_repository_id', 'head_repository_id',
})


class ReceiptBuildDenied(ValueError):
    """The authorization or independent stage evidence was unavailable."""


@dataclass(frozen=True)
class StageContext:
    """Host-pinned job context, independently verified rather than request-selected."""

    repository_id: int
    workflow: str
    workflow_id: int
    controller_sha: str
    workflow_sha: str
    run_id: int
    attempt: int
    job_id: int
    check_run_id: int


@dataclass(frozen=True)
class TargetEvidence:
    """Authenticated observation bytes and the target identity they establish."""

    target: str
    version: str
    serving_revision: str
    bundle_sha256: str
    observation_bytes: bytes


@dataclass(frozen=True)
class IntegrationEvidence:
    """An independently verified passing suite bound to a target observation."""

    target: str
    version: str
    serving_revision: str
    bundle_sha256: str
    target_observation_digest: str
    result: str
    evidence_bytes: bytes


def _deny():
    raise ReceiptBuildDenied('Stage receipt inputs are unavailable or inconsistent') from None


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            _deny()
        result[key] = value
    return result


def _parse_authorization(data):
    # This is the exact deterministic encoding emitted by repo-init-stage.py.
    if type(data) is not bytes or not 0 < len(data) <= MAX_AUTH_BYTES:
        _deny()
    try:
        record = json.loads(data.decode('utf-8'), object_pairs_hook=_unique,
                            parse_constant=lambda _: _deny())
        if type(record) is not dict or record.get('authorized') is not True:
            _deny()
        mode = record.get('mode')
        if (mode not in ('candidate', 'squash') or record.get('identity_schema') != 'repo-init-stage/v2'
                or set(record) != _COMMON | (_SQUASH if mode == 'squash' else frozenset())):
            _deny()
        encoded = (json.dumps(record, ensure_ascii=True, sort_keys=True, allow_nan=False) + '\n').encode('utf-8')
        if data != encoded:
            _deny()
        if not receipt._bundle_path(record['bundle_path']):
            _deny()
        return record
    except ReceiptBuildDenied:
        raise
    except (ValueError, TypeError, UnicodeError, RecursionError):
        _deny()


def _number(value):
    if (not isinstance(value, str) or not re.fullmatch(r'[1-9][0-9]{0,18}', value)
            or int(value) > receipt.MAX_ID):
        _deny()
    return int(value)


def _call_control(control, *args):
    # Discard callback exceptions and suppress ambient traceback context.
    try:
        return control(*args)
    except Exception:
        pass
    raise ReceiptBuildDenied('Stage receipt control unavailable') from None


def build_receipt(authorization_bytes, stage, target, integration, *,
                  verify_authorization, verify_stage_context,
                  verify_target_observation, verify_integration):
    """Return canonical *unsigned* receipt bytes, or deny.

    The host must independently verify the exact v2 authorization bytes and
    their current eligibility/producer provenance, the pinned stage context,
    the target observation including its content and custody, and the passing
    integration evidence. The target and integration callbacks receive the
    pinned stage context and exact immutable evidence objects, and every
    callback must return literal True. The target callback must not accept a
    source SHA supplied by the request as proof that the target served it.
    The integration result binds the same observation digest and deployed
    version. Receipt signing and completed-job verification are separate steps.
    """
    controls = (verify_authorization, verify_stage_context,
                verify_target_observation, verify_integration)
    if (not all(callable(control) for control in controls)
            or type(stage) is not StageContext or type(target) is not TargetEvidence
            or type(integration) is not IntegrationEvidence):
        _deny()
    try:
        auth = _parse_authorization(authorization_bytes)
        if (type(target.observation_bytes) is not bytes
                or not 0 < len(target.observation_bytes) <= MAX_OBSERVATION_BYTES
                or type(integration.evidence_bytes) is not bytes
                or not 0 < len(integration.evidence_bytes) <= MAX_OBSERVATION_BYTES):
            _deny()
        digest = 'sha256:' + hashlib.sha256(target.observation_bytes).hexdigest()
        if (type(stage.repository_id) is not int or stage.repository_id != _number(auth['repository_id'])
                or target.target != auth['target'] or target.serving_revision != auth['source_sha']
                or target.bundle_sha256 != auth['bundle_sha256']
                or integration.target != target.target or integration.version != target.version
                or integration.serving_revision != target.serving_revision
                or integration.bundle_sha256 != target.bundle_sha256
                or integration.target_observation_digest != digest or integration.result != 'success'):
            _deny()
        record = {key: value for key, value in auth.items()
                  if key not in ('authorized', 'identity_schema')}
        ids = _IDS | ({'triggering_push_run_id', 'triggering_push_attempt'}
                      if auth['mode'] == 'squash' else frozenset())
        for key in ids:
            record[key] = _number(record[key])
        record.update(schema=receipt.SCHEMA,
                      authorization_digest='sha256:' + hashlib.sha256(authorization_bytes).hexdigest(),
                      stage_workflow=stage.workflow,
                      stage_workflow_id=stage.workflow_id, stage_controller_sha=stage.controller_sha,
                      stage_workflow_sha=stage.workflow_sha, stage_run_id=stage.run_id,
                      stage_attempt=stage.attempt, stage_job_id=stage.job_id,
                      stage_check_run_id=stage.check_run_id, target_version=target.version,
                      target_observation_digest=digest, serving_revision=target.serving_revision,
                      result='success', integration_result=integration.result,
                      integration_evidence_digest='sha256:' + hashlib.sha256(integration.evidence_bytes).hexdigest())
        # Validate all structural and size invariants before trusting callbacks.
        output = receipt.encode_receipt(record)
        if (_call_control(verify_authorization, authorization_bytes) is not True
                or _call_control(verify_stage_context, stage) is not True
                or _call_control(verify_target_observation, stage, target) is not True
                or _call_control(verify_integration, stage, target, integration) is not True):
            _deny()
        return output
    except ReceiptBuildDenied:
        raise
    except Exception as error:
        raise ReceiptBuildDenied('Stage receipt inputs are unavailable or inconsistent') from error
