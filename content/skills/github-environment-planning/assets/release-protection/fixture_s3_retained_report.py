"""Read a version-pinned, compliance-locked settlement report from S3."""
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone


class RetainedReportError(RuntimeError):
    pass


_MAX_OBJECT = 1024 * 1024
_MAX_RECEIPT = 16384


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False).encode('ascii')


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate key')
        result[key] = value
    return result


def _single_attempt(client):
    retries = getattr(getattr(getattr(client, 'meta', None), 'config', None), 'retries', None)
    return (type(retries) is dict and type(retries.get('total_max_attempts')) is int
            and retries['total_max_attempts'] == 1 and 'max_attempts' not in retries)


def _digest(value):
    return type(value) is str and re.fullmatch(r'[0-9a-f]{64}', value) is not None


class S3RetainedReportReader:
    """Independent read-only confirmation; never retries an uncertain response."""
    def __init__(self, client, *, bucket, key_prefix, owner_account_id, runtime_account_id,
                 clock, min_retention_seconds):
        if (not callable(getattr(client, 'get_object', None)) or not _single_attempt(client)
                or type(bucket) is not str or not re.fullmatch(r'[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]', bucket)
                or type(key_prefix) is not str or not re.fullmatch(r'[A-Za-z0-9_./:@+=-]{1,512}/', key_prefix)
                or type(owner_account_id) is not str or not re.fullmatch(r'[0-9]{12}', owner_account_id)
                or type(runtime_account_id) is not str or not re.fullmatch(r'[0-9]{12}', runtime_account_id)
                or owner_account_id == runtime_account_id or not callable(clock)
                or type(min_retention_seconds) is not int or min_retention_seconds <= 0):
            raise RetainedReportError('Invalid retained report configuration')
        self._client, self._bucket, self._prefix = client, bucket, key_prefix
        self._owner, self._clock, self._minimum = owner_account_id, clock, min_retention_seconds

    def confirm_retained(self, report_ref, report_sha256, evidence_sha256, canonical_receipt_bytes):
        stream = None
        try:
            if (type(report_ref) is not str or not re.fullmatch(r'[A-Za-z0-9_./:@+=-]+#[A-Za-z0-9_./:@+=-]+', report_ref)
                    or len(report_ref) > 1024 or not _digest(report_sha256) or not _digest(evidence_sha256)
                    or type(canonical_receipt_bytes) is not bytes or not 0 < len(canonical_receipt_bytes) <= _MAX_RECEIPT
                    or not _single_attempt(self._client)):
                raise ValueError('invalid input')
            key, version = report_ref.split('#')
            if not key.startswith(self._prefix) or len(key) == len(self._prefix) or version == 'null':
                raise ValueError('invalid reference')
            now = self._clock()
            if type(now) is not datetime or now.tzinfo is None or now.utcoffset() is None:
                raise ValueError('invalid clock')
            response = self._client.get_object(Bucket=self._bucket, Key=key, VersionId=version,
                                               ExpectedBucketOwner=self._owner)
            if type(response) is not dict:
                raise ValueError('invalid response')
            stream = response.get('Body')
            metadata = response.get('ResponseMetadata')
            retain_until = response.get('ObjectLockRetainUntilDate')
            if (type(metadata) is not dict or type(metadata.get('HTTPStatusCode')) is not int
                    or metadata['HTTPStatusCode'] != 200 or type(metadata.get('RetryAttempts')) is not int
                    or metadata['RetryAttempts'] != 0 or response.get('VersionId') != version
                    or response.get('ObjectLockMode') != 'COMPLIANCE'
                    or type(retain_until) is not datetime or retain_until.tzinfo is None
                    or retain_until.utcoffset() is None
                    or retain_until <= now + timedelta(seconds=self._minimum)
                    or not callable(getattr(stream, 'read', None)) or not callable(getattr(stream, 'close', None))):
                raise ValueError('unconfirmed retention')
            chunks, size = [], 0
            while True:
                chunk = stream.read(_MAX_OBJECT + 1 - size)
                if type(chunk) is not bytes:
                    raise ValueError('invalid body')
                if not chunk:
                    break
                size += len(chunk)
                if size > _MAX_OBJECT:
                    raise ValueError('oversized body')
                chunks.append(chunk)
            raw = b''.join(chunks)
            envelope = json.loads(raw.decode('ascii'), object_pairs_hook=_unique,
                                  parse_constant=lambda _: (_ for _ in ()).throw(ValueError('constant')))
            if (type(envelope) is not dict or set(envelope) != {'version', 'report', 'evidence_sha256'}
                    or type(envelope['version']) is not int or envelope['version'] != 1
                    or type(envelope['report']) is not dict or _canonical(envelope) != raw
                    or envelope['evidence_sha256'] != evidence_sha256
                    or _canonical({'version': 1, 'result': 'verified', 'evidence_sha256': evidence_sha256,
                                   'report_sha256': report_sha256, 'report_ref': report_ref}) != canonical_receipt_bytes
                    or hashlib.sha256(_canonical(envelope['report'])).hexdigest() != report_sha256):
                raise ValueError('invalid envelope')
            close = stream.close
            stream = None
            close()
            confirmed_at = self._clock()
            if (type(confirmed_at) is not datetime or confirmed_at.tzinfo is None
                    or confirmed_at.utcoffset() is None or confirmed_at < now
                    or retain_until <= confirmed_at + timedelta(seconds=self._minimum)):
                raise ValueError('retention changed during confirmation')
            return True
        except Exception:
            raise RetainedReportError('Retained report confirmation unavailable') from None
        finally:
            if callable(getattr(stream, 'close', None)):
                try:
                    stream.close()
                except Exception:
                    raise RetainedReportError('Retained report confirmation unavailable') from None
