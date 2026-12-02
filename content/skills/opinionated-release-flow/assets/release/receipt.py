"""Strict, canonical stage-receipt data contract; it does not authenticate claims.

Only a separately qualified verifier can establish who signed these bytes,
the actual serving revision, producer provenance, or current authorization.
This codec neither signs a receipt nor authorizes a release.
"""
import hashlib
import json
import re


class ReceiptError(ValueError):
    """The submitted receipt cannot be interpreted under this version."""


SCHEMA = 'repo-init-stage-receipt/v1'
MAX_BYTES = 131072
MAX_ITEMS = 1000
MAX_ID = (1 << 63) - 1
_HEX40 = re.compile(r'[0-9a-f]{40}\Z')
_HEX64 = re.compile(r'[0-9a-f]{64}\Z')
_DIGEST = re.compile(r'sha256:[0-9a-f]{64}\Z')
_VERSION = re.compile(r'v(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\Z')
_ASSET = re.compile(r'[A-Za-z0-9][A-Za-z0-9._+\-]{0,254}\Z')
_PACKAGE_COMPONENT = re.compile(r'[A-Za-z0-9][A-Za-z0-9._+\-]{0,254}\Z')
_WORKFLOW = re.compile(r'\.github/workflows/[A-Za-z0-9._\-]{1,128}\.ya?ml\Z')

_COMMON = frozenset({
    'schema', 'mode', 'repository_id', 'pull_request', 'base_repository_id',
    'head_repository_id', 'base_ref', 'head_ref', 'final_head_sha', 'source_sha',
    'release_version', 'producer_workflow', 'producer_workflow_id',
    'producer_job_id', 'producer_check_run_id', 'producer_run_id', 'producer_attempt',
    'producer_run_sha', 'producer_workflow_sha', 'stage_controller_sha', 'stage_workflow_sha',
    'stage_workflow', 'stage_workflow_id', 'stage_job_id', 'stage_check_run_id',
    'stage_run_id', 'stage_attempt', 'artifact_id', 'archive_sha256',
    'bundle_path', 'bundle_sha256', 'attestation_digest', 'authorization_digest', 'target', 'target_version',
    'target_observation_digest', 'serving_revision', 'result',
    'integration_result', 'integration_evidence_digest', 'release_packages', 'asset_inventory', 'inventory_digest',
    'release_notes_digest',
})
_SQUASH = frozenset({
    'triggering_push_run_id', 'triggering_push_attempt', 'triggering_push_before_sha',
    'triggering_push_sha',
})
_IDS = frozenset({
    'repository_id', 'pull_request', 'base_repository_id', 'head_repository_id',
    'producer_workflow_id', 'producer_job_id', 'producer_check_run_id',
    'producer_run_id', 'producer_attempt', 'stage_workflow_id', 'stage_job_id',
    'stage_check_run_id', 'stage_run_id', 'stage_attempt', 'artifact_id',
})


def _require(condition, message):
    if not condition:
        raise ReceiptError(message)


def _match(pattern, value):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def _package(value):
    if not isinstance(value, str) or len(value) > 255:
        return False
    if value.startswith('@'):
        parts = value[1:].split('/')
        return len(parts) == 2 and all(_match(_PACKAGE_COMPONENT, part) for part in parts)
    return _match(_PACKAGE_COMPONENT, value)


def _bundle_path(value):
    if not isinstance(value, str) or not value or value.startswith('/') or re.match(r'^[A-Za-z]:', value):
        return False
    if any(ord(c) < 32 or 127 <= ord(c) <= 159 or c == '\\' for c in value):
        return False
    if any(part in ('', '.', '..') for part in value.split('/')):
        return False
    try:
        return len(value.encode('utf-8')) <= 1024
    except UnicodeError:
        return False


def _git_ref(value):
    if not isinstance(value, str) or not value.startswith('refs/heads/') or len(value) > 255:
        return False
    tail = value[len('refs/heads/'):]
    return bool(tail) and all(
        part and not part.startswith('.') and not part.endswith('.') and not part.endswith('.lock')
        for part in tail.split('/')
    ) and not any(x in value for x in ('..', '@{', '\\', '~', '^', ':', '?', '*', '[', ' ')) \
        and all(32 < ord(c) < 127 for c in value)


def _canonical(value):
    try:
        return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(',', ':'),
                          allow_nan=False).encode('ascii')
    except (TypeError, ValueError, RecursionError, UnicodeError):
        raise ReceiptError('Receipt is not canonical JSON data') from None


def inventory_digest(inventory):
    """Digest the canonical inventory format shared with the stage wrapper."""
    _validate_inventory(inventory)
    return 'sha256:' + hashlib.sha256(_canonical(inventory)).hexdigest()


def _validate_inventory(inventory):
    _require(type(inventory) is list and 0 < len(inventory) <= MAX_ITEMS,
             'Invalid asset inventory')
    names = []
    for asset in inventory:
        _require(type(asset) is dict and set(asset) == {'name', 'size', 'sha256'},
                 'Invalid asset fields')
        name, size, digest = asset['name'], asset['size'], asset['sha256']
        _require(_match(_ASSET, name) and name not in ('.', '..')
                 and type(size) is int and 0 <= size <= MAX_ID and _match(_HEX64, digest),
                 'Invalid asset identity')
        names.append(name)
    _require(names == sorted(set(names)), 'Asset inventory must be sorted and unique')


def validate_receipt(record):
    """Validate fields and internal consistency without authenticating the record."""
    _require(type(record) is dict, 'Receipt must be an object')
    mode = record.get('mode')
    _require(mode in ('candidate', 'squash') and record.get('schema') == SCHEMA,
             'Unknown receipt version or mode')
    _require(set(record) == _COMMON | (_SQUASH if mode == 'squash' else frozenset()),
             'Unexpected or missing receipt fields')
    for key in _IDS | ({'triggering_push_run_id', 'triggering_push_attempt'} if mode == 'squash' else set()):
        _require(type(record[key]) is int and 0 < record[key] <= MAX_ID,
                 'Invalid numeric identity: ' + key)
    _require(record['repository_id'] == record['base_repository_id'] == record['head_repository_id'],
             'Foreign repository')
    _require(_git_ref(record['base_ref']) and _git_ref(record['head_ref']), 'Invalid branch ref')
    _require(_match(_VERSION, record['release_version']) and len(record['release_version']) <= 64,
             'Invalid stable release version')
    for key in ('final_head_sha', 'source_sha', 'serving_revision', 'producer_run_sha',
                'producer_workflow_sha', 'stage_controller_sha', 'stage_workflow_sha'):
        _require(_match(_HEX40, record[key]), 'Invalid revision: ' + key)
    _require(record['source_sha'] == record['serving_revision'], 'Serving revision does not match source')
    if mode == 'candidate':
        _require(record['source_sha'] == record['final_head_sha'], 'Candidate source is not final head')
    else:
        for key in ('triggering_push_before_sha', 'triggering_push_sha'):
            _require(_match(_HEX40, record[key]), 'Invalid triggering push revision')
    _require(_match(_DIGEST, record['release_notes_digest']), 'Invalid release notes digest')
    for key in ('archive_sha256', 'bundle_sha256'):
        _require(_match(_HEX64, record[key]), 'Invalid content digest')
    _require(_match(_DIGEST, record['attestation_digest']), 'Invalid attestation digest')
    _require(_match(_DIGEST, record['authorization_digest']), 'Invalid authorization digest')
    _require(_bundle_path(record['bundle_path']), 'Invalid bundle path')
    for key in ('producer_workflow', 'stage_workflow'):
        _require(_match(_WORKFLOW, record[key]), 'Invalid workflow path')
    target = record['target']
    _require(isinstance(target, str) and 0 < len(target) <= 512
             and all(32 < ord(c) < 127 for c in target), 'Invalid target identifier')
    target_version = record['target_version']
    _require(isinstance(target_version, str) and 0 < len(target_version) <= 512
             and all(32 < ord(c) < 127 for c in target_version), 'Invalid target version')
    _require(_match(_DIGEST, record['target_observation_digest']), 'Invalid target observation digest')
    _require(record['result'] == 'success' and record['integration_result'] == 'success',
             'Receipt is not a passing integration result')
    _require(_match(_DIGEST, record['integration_evidence_digest']), 'Invalid integration evidence digest')
    packages = record['release_packages']
    _require(type(packages) is list and 0 < len(packages) <= MAX_ITEMS
             and all(_package(item) for item in packages)
             and packages == sorted(set(packages)), 'Invalid release packages')
    expected_inventory = inventory_digest(record['asset_inventory'])
    _require(record['inventory_digest'] == expected_inventory, 'Inventory digest mismatch')


def encode_receipt(record):
    """Return the unique bytes for a valid record; signatures must cover these bytes."""
    validate_receipt(record)
    data = _canonical(record)
    _require(len(data) <= MAX_BYTES, 'Receipt is too large')
    return data


def operation_identity(record):
    """Adapt fields for operations.py; callers must still authenticate the record."""
    validate_receipt(record)
    adapted = {
        'kind': record['mode'], 'source_sha': record['source_sha'],
        'result': record['result'], 'run_id': record['stage_run_id'],
        'run_attempt': record['stage_attempt'], 'job_id': record['stage_job_id'],
        'check_run_id': record['stage_check_run_id'], 'workflow_id': record['stage_workflow_id'],
    }
    if record['mode'] == 'squash':
        adapted['assets_digest'] = record['inventory_digest']
    return adapted


def _unique_pairs(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ReceiptError('Duplicate JSON key')
        obj[key] = value
    return obj


def parse_receipt(data):
    """Accept only exact canonical bytes and return the checked, unauthenticated object."""
    _require(type(data) is bytes and 0 < len(data) <= MAX_BYTES, 'Invalid receipt bytes')
    try:
        record = json.loads(data.decode('ascii'), object_pairs_hook=_unique_pairs,
                            parse_constant=lambda _: (_ for _ in ()).throw(ReceiptError('Invalid constant')))
    except ReceiptError:
        raise
    except (UnicodeError, ValueError, TypeError, RecursionError):
        raise ReceiptError('Invalid receipt JSON') from None
    _require(encode_receipt(record) == data, 'Receipt is not canonically encoded')
    return record
