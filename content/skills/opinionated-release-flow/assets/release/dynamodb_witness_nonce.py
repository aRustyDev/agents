"""Conditional DynamoDB witness nonce transport, not an independent authority.

An independently protected, durable quarantine gate must serialize and retain
an intent before each write, block reads and further writes on an ambiguous
outcome across process restarts, and resolve it only after independently
establishing the actual outcome and draining all in-flight requests. This
module does not implement that gate, enrollment, IAM, ingress, trusted time,
anti-rollback, recovery, signer custody, or an authorization fence. Raw table
writes, table replacement, restore or privileged administration can bypass it.
Before activation the client implementation, credentials, TLS, fixed regional
endpoint, finite timeouts and one total attempt with retries disabled must be
independently verified and protected. This adapter cannot establish those
properties from client metadata or a successful response. No TTL, deletion,
rollback or concurrent nonparticipating writer may be permitted.
"""
import hashlib
import json
import re
import uuid


class NonceStoreError(RuntimeError):
    """A nonce operation or its independent control is unavailable."""


def _require(value):
    if not value:
        raise NonceStoreError('Witness nonce operation denied') from None


def _valid_nonce(nonce):
    return type(nonce) is str and re.fullmatch(r'[0-9a-f]{64}', nonce) is not None


def _valid_binding(binding):
    return type(binding) is bytes and 0 < len(binding) <= 16384


def _valid_time(value):
    return type(value) is int and 0 <= value < 2**63


def _response_ok(value):
    meta = value.get('ResponseMetadata') if type(value) is dict else None
    return (type(meta) is dict and type(meta.get('HTTPStatusCode')) is int and meta['HTTPStatusCode'] == 200
            and type(meta.get('RetryAttempts')) is int and meta['RetryAttempts'] == 0)


class DynamoWitnessNonceStore:
    """Atomic reservation and consumption behind a separately protected gate.

    ``gate.begin(key, intent_bytes)`` must durably and exclusively quarantine
    the key and retain the exact canonical request *before* returning a ticket.
    The intent contains the pre-generated transaction token and nonsecret
    request needed for independent investigation, not authority to retry it.
    ``gate.finish``
    may clear that exact gate only for a definitive acknowledged transaction.
    ``gate.check_clear(key)`` must deny unresolved work and older in-flight
    requests, including after restart. Errors from begin or finish are also
    uncertain. The gate must be independently authenticated, protected against
    rollback and administrative bypass, and not simply stored in process memory.
    No implementation of these guarantees is included. A successful response
    from this class does not qualify that external service or the table.
    """
    def __init__(self, client, gate, *, table_arn, table_id, region, incarnation, domain):
        try:
            _require(type(region) is str and re.fullmatch(r'[a-z]{2}(?:-gov)?-[a-z]+-[0-9]+', region)
                     and type(table_arn) is str
                     and re.fullmatch(r'arn:aws:dynamodb:' + re.escape(region) + r':[0-9]{12}:table/[A-Za-z0-9_.-]{3,255}', table_arn)
                     and type(table_id) is str and re.fullmatch(r'[a-f0-9-]{36}', table_id)
                     and type(incarnation) is str and re.fullmatch(r'[a-f0-9]{64}', incarnation)
                     and type(domain) is str and re.fullmatch(r'[a-f0-9]{64}', domain)
                     and all(callable(getattr(client, name, None)) for name in
                             ('describe_table', 'describe_time_to_live', 'transact_write_items', 'transact_get_items'))
                     and all(callable(getattr(gate, name, None)) for name in ('begin', 'finish', 'check_clear')))
            self._client, self._gate, self._table, self._table_id = client, gate, table_arn, table_id
            self._prefix = hashlib.sha256(b'repo-init-witness-nonce-v1\0' +
                                          (table_arn + '\0' + table_id + '\0' + incarnation + '\0' + domain).encode('ascii')).hexdigest()
            return
        except Exception:
            pass
        raise NonceStoreError('Witness nonce configuration denied') from None

    def _table_check(self):
        result = self._client.describe_table(TableName=self._table)
        _require(_response_ok(result))
        table = result['Table']
        _require(type(table) is dict and table.get('TableArn') == self._table
                 and table.get('TableId') == self._table_id and table.get('TableStatus') == 'ACTIVE'
                 and not table.get('Replicas') and not table.get('GlobalTableVersion')
                 and table.get('KeySchema') == [{'AttributeName': 'pk', 'KeyType': 'HASH'},
                                               {'AttributeName': 'sk', 'KeyType': 'RANGE'}]
                 and type(table.get('AttributeDefinitions')) is list and len(table['AttributeDefinitions']) == 2
                 and {(item['AttributeName'], item['AttributeType']) for item in table['AttributeDefinitions']}
                     == {('pk', 'S'), ('sk', 'S')})
        ttl = self._client.describe_time_to_live(TableName=self._table)
        _require(_response_ok(ttl) and type(ttl.get('TimeToLiveDescription')) is dict
                 and ttl['TimeToLiveDescription'].get('TimeToLiveStatus') == 'DISABLED')

    def _keys(self, nonce, binding):
        _require(_valid_nonce(nonce) and _valid_binding(binding))
        digest = hashlib.sha256(b'repo-init-witness-binding-v1\0' + binding).hexdigest()
        b = {'pk': {'S': self._prefix + '#binding#' + digest}, 'sk': {'S': 'state'}}
        n = {'pk': {'S': self._prefix + '#nonce#' + nonce}, 'sk': {'S': 'tombstone'}}
        return digest, b, n

    def _write(self, binding_digest, operation, actions):
        # The separate gate must remain closed after any uncertain failure.
        request = {'ClientRequestToken': str(uuid.uuid4()), 'TransactItems': actions}
        intent = json.dumps({'version': 1, 'table_arn': self._table, 'table_id': self._table_id,
                             'partition': self._prefix, 'binding': binding_digest, 'operation': operation,
                             'request': request}, sort_keys=True, separators=(',', ':'),
                            ensure_ascii=True, allow_nan=False).encode('ascii')
        _require(0 < len(intent) <= 16384)
        request_digest = hashlib.sha256(intent).hexdigest()
        ticket = self._gate.begin(binding_digest, intent)
        _require(type(ticket) is bytes and 0 < len(ticket) <= 4096)
        result = self._client.transact_write_items(**request)
        _require(_response_ok(result))
        self._table_check()
        _require(self._gate.finish(ticket, request_digest) is True)
        _require(self._gate.check_clear(binding_digest) is True)
        return True

    def reserve(self, nonce, binding, expires_at):
        try:
            digest, b, n = self._keys(nonce, binding)
            _require(_valid_time(expires_at) and expires_at > 0)
            self._table_check()
            bitem = {**b, 'binding': {'S': digest}, 'nonce': {'S': nonce},
                     'expires': {'N': str(expires_at)}, 'status': {'S': 'reserved'}}
            nitem = {**n, 'binding': {'S': digest}}
            action = [{'Put': {'TableName': self._table, 'Item': item,
                               'ConditionExpression': 'attribute_not_exists(#pk) AND attribute_not_exists(#sk)',
                               'ExpressionAttributeNames': {'#pk': 'pk', '#sk': 'sk'}}} for item in (bitem, nitem)]
            return self._write(digest, 'reserve', action)
        except Exception:
            pass
        raise NonceStoreError('Witness nonce reservation unavailable or uncertain') from None

    def consume(self, nonce, binding, now):
        try:
            digest, b, n = self._keys(nonce, binding)
            _require(_valid_time(now))
            self._table_check()
            actions = [
                {'Update': {'TableName': self._table, 'Key': b,
                            'UpdateExpression': 'SET #status = :consumed',
                            'ConditionExpression': '#binding = :binding AND #nonce = :nonce AND #status = :reserved AND #expires > :now',
                            'ExpressionAttributeNames': {'#binding': 'binding', '#nonce': 'nonce', '#status': 'status', '#expires': 'expires'},
                            'ExpressionAttributeValues': {':binding': {'S': digest}, ':nonce': {'S': nonce},
                                                          ':reserved': {'S': 'reserved'}, ':consumed': {'S': 'consumed'}, ':now': {'N': str(now)}}}},
                {'ConditionCheck': {'TableName': self._table, 'Key': n,
                                    'ConditionExpression': '#binding = :binding',
                                    'ExpressionAttributeNames': {'#binding': 'binding'},
                                    'ExpressionAttributeValues': {':binding': {'S': digest}}}}]
            return self._write(digest, 'consume', actions)
        except Exception:
            pass
        raise NonceStoreError('Witness nonce consumption unavailable or uncertain') from None

    def check_consumed(self, nonce, binding, now):
        try:
            digest, b, n = self._keys(nonce, binding)
            _require(_valid_time(now) and self._gate.check_clear(digest) is True)
            self._table_check()
            response = self._client.transact_get_items(TransactItems=[
                {'Get': {'TableName': self._table, 'Key': b}}, {'Get': {'TableName': self._table, 'Key': n}}])
            _require(_response_ok(response))
            values = response.get('Responses') if type(response) is dict else None
            _require(type(values) is list and len(values) == 2 and all(type(v) is dict and set(v) == {'Item'} for v in values))
            row, marker = values[0]['Item'], values[1]['Item']
            _require(type(row) is dict and set(row) == {'pk', 'sk', 'binding', 'nonce', 'expires', 'status'}
                     and row['pk'] == b['pk'] and row['sk'] == b['sk'] and row['binding'] == {'S': digest}
                     and row['nonce'] == {'S': nonce} and row['status'] == {'S': 'consumed'}
                     and type(row['expires']) is dict and set(row['expires']) == {'N'}
                     and type(row['expires']['N']) is str and len(row['expires']['N']) <= 19
                     and re.fullmatch(r'[1-9][0-9]*', row['expires']['N'])
                     and 0 < int(row['expires']['N']) < 2**63 and now < int(row['expires']['N'])
                     and marker == {**n, 'binding': {'S': digest}})
            self._table_check()
            _require(self._gate.check_clear(digest) is True)
            return True
        except Exception:
            pass
        raise NonceStoreError('Witness nonce state unavailable or denied') from None
