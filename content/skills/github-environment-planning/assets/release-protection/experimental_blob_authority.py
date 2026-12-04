"""Unwired Azure Blob conditional-store authority core; not a qualified service.

The injected transport must authenticate to the configured *primary* Azure
Blob endpoint, pin the independent account/container/blob identity, issue a
single GET or Put Blob with exactly the supplied If-Match, and never retry a
write after an ambiguous response. It must expose only complete responses.
No network or credential handling is provided here.

This core cannot enforce its own exclusivity: it must run inside an independently
administered authority service whose identity exclusively controls the blob.
Unconditional writes, deletion, credential theft, policy changes, restoring an
older blob, regional failover losing acknowledged writes, and service or Azure
administration compromise can defeat it. WORM retention is audit evidence,
not an automatic monotonic head. All are outside this module's control.
Version 2 includes a narrowly modeled operation target. It cannot prove that
an arbitrary action actually used that target or qualify recovery after loss.
Version 1 blobs lack target identity and are rejected, not migrated in place.
The settled current head no longer contains the target. A separately protected
immutable history of every intent and settlement is required for later recovery;
this core neither establishes nor verifies that history.
"""

from dataclasses import asdict
import json
import re
from typing import Protocol

import experimental_checkpoint as checkpoint


class BlobAuthorityError(checkpoint.CheckpointError):
    """The independent conditional-store response was not trustworthy."""


class BlobTransport(Protocol):
    def get(self) -> tuple[int, str, bytes]:
        """GET the pinned primary blob, returning status, strong ETag and body."""

    def put(self, body: bytes, *, if_match: str) -> int:
        """Send one conditional Put Blob and return its HTTP status."""


def _encode(record: checkpoint.Record) -> bytes:
    checkpoint._validate(record)
    return json.dumps({'version': 2, 'domain': record.domain, 'generation': record.generation,
                       'phase': record.phase, 'digest': record.digest,
                       'operation': record.operation, 'target': asdict(record.target) if record.target is not None else None}, sort_keys=True,
                      separators=(',', ':'), ensure_ascii=True).encode('ascii')


def _decode(body: bytes) -> checkpoint.Record:
    if type(body) is not bytes or len(body) > 1024:
        raise BlobAuthorityError('invalid blob body')
    try:
        def pairs(items):
            result = {}
            for key, value in items:
                if key in result:
                    raise ValueError('duplicate key')
                result[key] = value
            return result
        data = json.loads(body.decode('ascii'), object_pairs_hook=pairs)
        if (not isinstance(data, dict)
                or set(data) != {'version', 'domain', 'generation', 'phase', 'digest', 'operation', 'target'}
                or type(data['version']) is not int or data.pop('version') != 2):
            raise ValueError('unexpected fields')
        if data['target'] is not None:
            if (type(data['target']) is not dict or set(data['target']) !=
                    {'kind', 'repository_id', 'resource', 'action', 'run_id', 'attempt', 'deployment_id',
                     'protected_job_id', 'before'}):
                raise ValueError('invalid target fields')
            data['target'] = checkpoint.Target(**data['target'])
        record = checkpoint._validate(checkpoint.Record(**data))
        if _encode(record) != body:
            raise ValueError('noncanonical record')
        return record
    except (ValueError, TypeError, UnicodeError, checkpoint.CheckpointError) as exc:
        raise BlobAuthorityError('invalid blob record') from exc


def _transition(expected: checkpoint.Record, replacement: checkpoint.Record, domain: str) -> None:
    checkpoint._validate(expected)
    checkpoint._validate(replacement)
    if (expected.domain != domain or replacement.domain != domain
            or replacement.generation != expected.generation + 1):
        raise BlobAuthorityError('invalid authority domain or generation')
    if expected.phase == 'settled':
        if replacement.phase != 'intent' or replacement.digest != expected.digest:
            raise BlobAuthorityError('invalid intent transition')
    elif replacement.phase != 'settled':
        raise BlobAuthorityError('invalid settlement transition')


class BlobAuthority:
    """Apply checkpoint state transitions with single-object optimistic CAS.

    Existing anchor provisioning, separate caller authorization, recovery
    evidence verification, rollback-resistant administration and complete
    protected snapshots are external requirements. This class neither proves
    nor establishes any of them. ETags may only be used within the pinned
    primary storage incarnation; an unknown or changed incarnation must block.
    In particular, it does not authenticate or distinguish a recovery caller;
    an authority service must enforce that boundary before accepting settlement.
    The service must securely supply an independently pinned repository ID;
    a caller must not choose that configuration or bypass the service.
    """

    def __init__(self, transport: BlobTransport, domain: str, *, repository_id: int):
        if type(domain) is not str or not re.fullmatch(r'[0-9a-f]{64}', domain):
            raise BlobAuthorityError('invalid pinned domain')
        if type(repository_id) is not int or not 0 < repository_id < 2**63:
            raise BlobAuthorityError('invalid pinned repository')
        self._transport = transport
        self._domain = domain
        self._repository_id = repository_id

    def _check_repository(self, record):
        if record.phase == 'intent' and record.target.repository_id != self._repository_id:
            raise BlobAuthorityError('blob repository mismatch')

    def _get(self) -> tuple[checkpoint.Record, str]:
        status, etag, body = self._transport.get()
        if (type(status) is not int or status != 200 or type(etag) is not str
                or not re.fullmatch(r'"[A-Za-z0-9]{1,128}"', etag)):
            raise BlobAuthorityError('blob unavailable or invalid strong ETag')
        record = _decode(body)
        if record.domain != self._domain:
            raise BlobAuthorityError('blob domain mismatch')
        self._check_repository(record)
        return record, etag

    def read(self) -> checkpoint.Record:
        return self._get()[0]

    def compare_and_swap(self, expected: checkpoint.Record, replacement: checkpoint.Record) -> bool:
        _transition(expected, replacement, self._domain)
        self._check_repository(expected)
        self._check_repository(replacement)
        current, etag = self._get()
        if current != expected:
            return False
        # Exactly one conditional write. Exceptions and unknown statuses are
        # ambiguous and must propagate without retry or a later action.
        status = self._transport.put(_encode(replacement), if_match=etag)
        if type(status) is not int:
            raise BlobAuthorityError('invalid write response')
        if status == 201:
            return True
        if status == 412:
            return False
        raise BlobAuthorityError('ambiguous conditional write response')
