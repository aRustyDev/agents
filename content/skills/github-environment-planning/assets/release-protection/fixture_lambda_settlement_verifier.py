"""Adapter to an independently qualified, version-pinned settlement verifier.

This module does not establish outcome, sender drainage, provider isolation,
report retention or invocation authenticity. Those are trusted external
obligations, not facts inferred from a successful Lambda response.
"""
import base64
import hashlib
import json
import re


class SettlementVerifierError(RuntimeError):
    pass


_MAX_EVIDENCE = 1024 * 1024
_MAX_RESPONSE = 16384


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False).encode('ascii')


def _unique(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError('duplicate field')
        value[key] = item
    return value


def _digest(value):
    return type(value) is str and re.fullmatch(r'[0-9a-f]{64}', value) is not None


def _parse(raw):
    return json.loads(raw.decode('ascii'), object_pairs_hook=_unique,
                      parse_constant=lambda _: (_ for _ in ()).throw(ValueError('constant')))


def _single_attempt(client):
    retries = getattr(getattr(getattr(client, 'meta', None), 'config', None), 'retries', None)
    return (type(retries) is dict and type(retries.get('total_max_attempts')) is int
            and retries['total_max_attempts'] == 1 and 'max_attempts' not in retries)


def _response_bytes(response, version):
    stream = response.get('Payload') if type(response) is dict else None
    try:
        if (type(response) is not dict or type(response.get('StatusCode')) is not int
                or response['StatusCode'] != 200 or response.get('ExecutedVersion') != version
                or 'FunctionError' in response or type(response.get('ResponseMetadata')) is not dict
                or type(response['ResponseMetadata'].get('HTTPStatusCode')) is not int
                or response['ResponseMetadata']['HTTPStatusCode'] != 200
                or type(response['ResponseMetadata'].get('RetryAttempts')) is not int
                or response['ResponseMetadata']['RetryAttempts'] != 0
                or not callable(getattr(stream, 'read', None)) or not callable(getattr(stream, 'close', None))):
            raise ValueError('unconfirmed invocation')
        chunks, size = [], 0
        while True:
            chunk = stream.read(_MAX_RESPONSE + 1 - size)
            if type(chunk) is not bytes:
                raise ValueError('invalid payload')
            if not chunk:
                break
            size += len(chunk)
            if size > _MAX_RESPONSE:
                raise ValueError('oversized payload')
            chunks.append(chunk)
        if not size:
            raise ValueError('empty payload')
        return b''.join(chunks)
    finally:
        if callable(getattr(stream, 'close', None)):
            stream.close()


class LambdaSettlementVerifier:
    """One qualified invocation plus independent durable-report confirmation."""
    def __init__(self, client, *, function_arn, runtime_account_id, confirm_retained):
        if (type(function_arn) is not str or type(runtime_account_id) is not str
                or not re.fullmatch(r'[0-9]{12}', runtime_account_id)
                or not callable(getattr(client, 'invoke', None)) or not callable(confirm_retained)
                or not _single_attempt(client)):
            raise SettlementVerifierError('Invalid verifier configuration')
        match = re.fullmatch(r'arn:aws:lambda:[a-z]{2}(?:-gov)?-[a-z]+-[0-9]+:([0-9]{12}):function:'
                             r'[A-Za-z0-9_-]{1,64}:([1-9][0-9]{0,18})', function_arn)
        if match is None or match.group(1) == runtime_account_id:
            raise SettlementVerifierError('Verifier must be a distinct-account published version')
        self._client, self._arn, self._version, self._confirm = client, function_arn, match.group(2), confirm_retained

    def __call__(self, evidence):
        try:
            if type(evidence) is not bytes or not 0 < len(evidence) <= _MAX_EVIDENCE:
                raise ValueError('invalid evidence')
            if not _single_attempt(self._client):
                raise ValueError('SDK retries are not disabled')
            digest = hashlib.sha256(evidence).hexdigest()
            request = _json({'version': 1, 'evidence_base64': base64.b64encode(evidence).decode('ascii'),
                             'evidence_sha256': digest})
            response = self._client.invoke(FunctionName=self._arn, InvocationType='RequestResponse', Payload=request)
            raw = _response_bytes(response, self._version)
            value = _parse(raw)
            if type(value) is str:
                # The managed Lambda runtime serializes its Python return to
                # JSON. Wrap the receipt so its exact canonical bytes survive.
                raw = base64.b64decode(value, validate=True)
                if not raw or base64.b64encode(raw).decode('ascii') != value:
                    raise ValueError('invalid receipt encoding')
                value = _parse(raw)
            if (type(value) is not dict or set(value) != {'version', 'result', 'evidence_sha256', 'report_sha256', 'report_ref'}
                    or type(value['version']) is not int or value['version'] != 1 or value['result'] != 'verified'
                    or value['evidence_sha256'] != digest or not _digest(value['report_sha256'])
                    or type(value['report_ref']) is not str
                    or not re.fullmatch(r'[A-Za-z0-9_./:#@+=-]{1,1024}', value['report_ref'])
                    or _json(value) != raw):
                raise ValueError('invalid verifier report')
            if self._confirm(value['report_ref'], value['report_sha256'], digest, raw) is not True:
                raise ValueError('report not independently retained')
            return raw
        except Exception:
            raise SettlementVerifierError('Independent settlement verification unavailable') from None
