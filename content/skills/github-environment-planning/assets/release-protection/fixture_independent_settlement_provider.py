"""Verifier operated separately from the fixture runtime. See the contract."""
import base64
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone


class VerificationUnavailable(RuntimeError):
    pass


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False).encode('ascii')


def _parse(raw):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('duplicate key')
            result[key] = value
        return result
    value = json.loads(raw.decode('ascii'), object_pairs_hook=unique,
                       parse_constant=lambda _: (_ for _ in ()).throw(ValueError('constant')))
    if canonical(value) != raw:
        raise ValueError('noncanonical JSON')
    return value


def _time(value):
    if type(value) is not str or not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ', value):
        raise ValueError('invalid timestamp')
    return datetime.strptime(value, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)


def _read(stream, limit):
    try:
        if not callable(getattr(stream, 'read', None)) or not callable(getattr(stream, 'close', None)):
            raise ValueError('invalid stream')
        result = bytearray()
        while True:
            chunk = stream.read(limit + 1 - len(result))
            if type(chunk) is not bytes:
                raise ValueError('invalid stream')
            if not chunk:
                return bytes(result)
            result.extend(chunk)
            if len(result) > limit:
                raise ValueError('oversized stream')
    finally:
        if callable(getattr(stream, 'close', None)):
            stream.close()


def _single(client):
    retries = getattr(getattr(getattr(client, 'meta', None), 'config', None), 'retries', None)
    return type(retries) is dict and type(retries.get('total_max_attempts')) is int and retries['total_max_attempts'] == 1 and 'max_attempts' not in retries


def _confirmed(response):
    meta = response.get('ResponseMetadata') if type(response) is dict else None
    return type(meta) is dict and type(meta.get('HTTPStatusCode')) is int and meta['HTTPStatusCode'] == 200 and type(meta.get('RetryAttempts')) is int and meta['RetryAttempts'] == 0


def _version(value):
    return type(value) is str and value != 'null' and re.fullmatch(r'[A-Za-z0-9_./:@+=-]{1,512}', value) is not None


class IndependentSettlementProvider:
    def __init__(self, client, *, bucket, owner, approval_prefix, report_prefix, repository_id, recovery_role, clock, retention_seconds):
        if (not _single(client) or not callable(getattr(client, 'get_object', None)) or not callable(getattr(client, 'put_object', None))
                or type(bucket) is not str or not re.fullmatch(r'[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]', bucket)
                or type(owner) is not str or not re.fullmatch(r'[0-9]{12}', owner)
                or any(type(p) is not str or not re.fullmatch(r'[A-Za-z0-9_./:@+=-]{1,300}/', p) for p in (approval_prefix, report_prefix))
                or approval_prefix.startswith(report_prefix) or report_prefix.startswith(approval_prefix)
                or any(type(v) is not str or not v for v in (repository_id, recovery_role))
                or not callable(clock) or type(retention_seconds) is not int or retention_seconds <= 0):
            raise VerificationUnavailable('Invalid configuration')
        self.client, self.bucket, self.owner = client, bucket, owner
        self.approval_prefix, self.report_prefix = approval_prefix, report_prefix
        self.repository_id, self.recovery_role = repository_id, recovery_role
        self.clock, self.retention_seconds = clock, retention_seconds

    def verify(self, request):
        try:
            if not _single(self.client) or type(request) is not dict or set(request) != {'version', 'evidence_base64', 'evidence_sha256'} or type(request['version']) is not int or request['version'] != 1:
                raise ValueError('invalid request')
            raw = base64.b64decode(request['evidence_base64'], validate=True)
            if not 0 < len(raw) <= 1024 * 1024 or base64.b64encode(raw).decode('ascii') != request['evidence_base64']:
                raise ValueError('invalid evidence')
            digest = hashlib.sha256(raw).hexdigest()
            if request['evidence_sha256'] != digest:
                raise ValueError('digest mismatch')
            evidence = _parse(raw)
            if type(evidence) is not dict or set(evidence) != {'settlement', 'slot', 'effects', 'inbox'} or type(evidence['settlement']) is not dict:
                raise ValueError('invalid evidence')
            settlement = evidence['settlement']
            if (set(settlement) != {'kind', 'operation_id', 'generation', 'revision', 'head', 'recovery_role', 'report_digest', 'inbox'}
                    or settlement['report_digest'] != '0' * 64 or type(settlement['inbox']) is not dict
                    or set(settlement['inbox']) != {'kind', 'payload'} or type(settlement['inbox']['payload']) is not dict
                    or type(evidence['inbox']) is not dict or type(evidence['effects']) is not list or not evidence['effects']):
                raise ValueError('invalid evidence shape')
            binding = {name: settlement[name] for name in ('revision', 'head', 'operation_id', 'generation', 'kind', 'recovery_role')}
            binding.update(slot=evidence['slot'], repository_id=self.repository_id)
            if (type(binding['revision']) is not int or binding['revision'] <= 0 or type(binding['generation']) is not int or binding['generation'] <= 0
                    or type(binding['head']) is not str or not re.fullmatch(r'[0-9a-f]{64}', binding['head'])
                    or binding['recovery_role'] != self.recovery_role
                    or type(binding['operation_id']) is not str or not re.fullmatch(r'[A-Za-z0-9_-]{16,128}', binding['operation_id'])
                    or (binding['kind'], binding['slot']) not in (('park', 'release'), ('resolve', 'release'), ('writer', 'writer'))):
                raise ValueError('invalid binding')
            expected_event = {'park': 'park', 'resolve': 'resolve', 'writer': 'writer_update'}[binding['kind']]
            if settlement['inbox']['kind'] != expected_event:
                raise ValueError('invalid settlement event')
            kinds = []
            graph_mints = set()
            graph_revocations = set()
            for item in evidence['effects']:
                if type(item) is not dict or set(item) != {'status', 'effect'} or item['status'] != 'effect_observed' or type(item['effect']) is not dict:
                    raise ValueError('invalid effect')
                effect = item['effect']
                if (set(effect) != {'reservation', 'effect_id', 'kind', 'request_digest', 'app', 'mint_effect_id', 'target'}
                        or type(effect['reservation']) is not dict or set(effect['reservation']) != {'origin', 'repository_id', 'operation_id', 'generation'}
                        or type(effect['reservation']['repository_id']) is not int or str(effect['reservation']['repository_id']) != self.repository_id
                        or effect['reservation']['operation_id'] != binding['operation_id']
                        or type(effect['reservation']['generation']) is not int or effect['reservation']['generation'] != binding['generation']
                        or type(effect['app']) is not dict or set(effect['app']) != {'app_id', 'installation_id', 'role'}
                        or effect['kind'] not in ('token_mint', 'token_revoke', 'callback_reject', 'variable_patch')
                        or type(effect['effect_id']) is not str or not re.fullmatch(r'[0-9a-f]{32}', effect['effect_id'])):
                    raise ValueError('invalid effect scope')
                kinds.append(effect['kind'])
                if effect['app']['role'] == 'graph_reader' and effect['kind'] == 'token_mint':
                    graph_mints.add(effect['effect_id'])
                if effect['app']['role'] == 'graph_reader' and effect['kind'] == 'token_revoke':
                    graph_revocations.add(effect['mint_effect_id'])
            if ((binding['kind'] == 'park' and (not graph_mints or not graph_mints <= graph_revocations or 'callback_reject' in kinds or 'variable_patch' in kinds))
                    or (binding['kind'] == 'resolve' and kinds.count('callback_reject') != 1)
                    or (binding['kind'] == 'writer' and kinds.count('variable_patch') != 1)):
                raise ValueError('invalid effect set')
            now = self.clock()
            if type(now) is not datetime or now.tzinfo is None or now.utcoffset() is None:
                raise ValueError('invalid clock')
            binding_digest = hashlib.sha256(canonical(binding)).hexdigest()
            response = self.client.get_object(Bucket=self.bucket, Key=self.approval_prefix + binding_digest + '.json', ExpectedBucketOwner=self.owner)
            stream = response.get('Body') if type(response) is dict else None
            try:
                retain = response.get('ObjectLockRetainUntilDate')
                if (not _confirmed(response) or not _version(response.get('VersionId')) or response.get('ObjectLockMode') != 'COMPLIANCE'
                        or type(retain) is not datetime or retain.tzinfo is None or retain.utcoffset() is None or retain <= now):
                    raise ValueError('approval not retained')
                approval = _parse(_read(stream, 65536))
                stream = None
            finally:
                if callable(getattr(stream, 'close', None)):
                    stream.close()
            if (type(approval) is not dict or set(approval) != {'version', 'binding', 'not_before', 'expires', 'effect_verification', 'sender_drain_verification'}
                    or type(approval['version']) is not int or approval['version'] != 1 or canonical(approval['binding']) != canonical(binding)
                    or any(type(approval[k]) is not str or not 1 <= len(approval[k]) <= 8192 or not approval[k].strip() for k in ('effect_verification', 'sender_drain_verification'))
                    or not _time(approval['not_before']) <= now < _time(approval['expires'])
                    or not timedelta(0) < _time(approval['expires']) - _time(approval['not_before']) <= timedelta(seconds=300)
                    or retain < _time(approval['expires'])):
                raise ValueError('invalid approval')
            checked = self.clock()
            if (type(checked) is not datetime or checked.tzinfo is None or checked.utcoffset() is None
                    or checked < now or checked >= _time(approval['expires']) or retain <= checked):
                raise ValueError('approval expired during verification')
            report = {'version': 1, 'evidence_sha256': digest, 'binding': binding, 'approval': approval, 'approval_version': response['VersionId']}
            report_digest = hashlib.sha256(canonical(report)).hexdigest()
            envelope = canonical({'version': 1, 'report': report, 'evidence_sha256': digest})
            key = self.report_prefix + binding_digest + '.json'
            checksum = base64.b64encode(hashlib.sha256(envelope).digest()).decode('ascii')
            written = self.client.put_object(Bucket=self.bucket, Key=key, Body=envelope, IfNoneMatch='*', ExpectedBucketOwner=self.owner,
                ObjectLockMode='COMPLIANCE', ObjectLockRetainUntilDate=now + timedelta(seconds=self.retention_seconds),
                ChecksumAlgorithm='SHA256', ChecksumSHA256=checksum)
            if not _confirmed(written) or not _version(written.get('VersionId')) or written.get('ChecksumSHA256') != checksum:
                raise ValueError('unconfirmed write')
            finished = self.clock()
            if (type(finished) is not datetime or finished.tzinfo is None or finished.utcoffset() is None
                    or finished < checked or finished >= _time(approval['expires']) or retain <= finished):
                raise ValueError('approval expired after write')
            ref = key + '#' + written['VersionId']
            if len(ref) > 1024:
                raise ValueError('invalid reference')
            return canonical({'version': 1, 'result': 'verified', 'evidence_sha256': digest, 'report_sha256': report_digest, 'report_ref': ref})
        except Exception:
            raise VerificationUnavailable('Independent verification unavailable') from None
