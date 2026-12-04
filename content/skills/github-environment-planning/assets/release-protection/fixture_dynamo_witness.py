"""Private provider for a separately administered, pre-enrolled witness row.

No enrollment, reset, retry or reconciliation is implemented. The runtime
must independently qualify IAM/admin separation, client retry behavior and the
physical table identity; a mock or an account boundary does not establish it.
"""
from dataclasses import asdict
import hashlib
import json
import re

import fixture_witnessed_journal as witness


class DynamoWitnessError(RuntimeError):
    pass


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False)


def _unique(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError('duplicate field')
        value[key] = item
    return value


def _digest(value):
    return type(value) is str and re.fullmatch(r'[0-9a-f]{64}', value) is not None


def _validate(state, pins):
    if (type(state) is not witness.WitnessState or state.pins != pins
            or type(state.revision) is not int or not 1 <= state.revision < 2**63
            or not _digest(state.history_digest)):
        raise DynamoWitnessError('Invalid witness state')
    if state.phase == 'sealed':
        if state.next_revision is not None or state.next_entry_digest is not None:
            raise DynamoWitnessError('Invalid sealed state')
    elif state.phase == 'pending':
        if (type(state.next_revision) is not int or state.next_revision != state.revision + 1
                or not _digest(state.next_entry_digest)):
            raise DynamoWitnessError('Invalid pending state')
    else:
        raise DynamoWitnessError('Invalid witness phase')
    return state


def _encode(state, pins):
    return _json(asdict(_validate(state, pins)))


def _decode(raw, pins):
    try:
        if type(raw) is not str or len(raw) > 8192:
            raise ValueError('invalid row')
        obj = json.loads(raw, object_pairs_hook=_unique,
                         parse_constant=lambda _: (_ for _ in ()).throw(ValueError('constant')))
        if type(obj) is not dict or set(obj) != {'pins', 'phase', 'revision', 'history_digest', 'next_revision', 'next_entry_digest'}:
            raise ValueError('invalid fields')
        obj['pins'] = witness.Pins(**obj['pins'])
        state = witness.WitnessState(**obj)
        if _encode(state, pins) != raw:
            raise ValueError('noncanonical')
        return state
    except Exception:
        raise DynamoWitnessError('Witness row unavailable or invalid') from None


class DynamoWitness:
    """Strongly consistent reads and exact whole-row conditional updates."""
    def __init__(self, client, *, table_arn, table_id, region, pins):
        if (type(pins) is not witness.Pins or type(region) is not str
                or not re.fullmatch(r'[a-z]{2}(?:-gov)?-[a-z]+-[0-9]+', region)
                or type(table_arn) is not str
                or not re.fullmatch(rf'arn:aws:dynamodb:{re.escape(region)}:[0-9]{{12}}:table/[A-Za-z0-9_.-]{{3,255}}', table_arn)
                or type(table_id) is not str or not re.fullmatch(r'[a-f0-9-]{36}', table_id)
                or pins.witness_identity != f'{table_arn}#{table_id}'
                or pins.journal_identity.split('#', 1)[0] == table_arn
                or any(not callable(getattr(client, name, None)) for name in ('describe_table', 'get_item', 'update_item'))):
            raise DynamoWitnessError('Invalid pinned witness configuration')
        self._client, self._table, self._table_id, self._pins = client, table_arn, table_id, pins
        digest = hashlib.sha256(b'issue-868/dynamo-witness/v1\0' + _json(asdict(pins)).encode('ascii')).hexdigest()
        self._key = {'pk': {'S': 'issue-868#witness#' + digest}, 'sk': {'S': 'witness'}}

    def _check_table(self):
        try:
            table = self._client.describe_table(TableName=self._table)['Table']
            if (table['TableArn'] != self._table or table['TableId'] != self._table_id
                    or table['TableStatus'] != 'ACTIVE' or table.get('Replicas') or table.get('GlobalTableVersion')
                    or table['KeySchema'] != [{'AttributeName': 'pk', 'KeyType': 'HASH'},
                                              {'AttributeName': 'sk', 'KeyType': 'RANGE'}]
                    or {(x['AttributeName'], x['AttributeType']) for x in table['AttributeDefinitions']}
                       != {('pk', 'S'), ('sk', 'S')}):
                raise ValueError('wrong table')
        except Exception:
            raise DynamoWitnessError('Witness table unavailable or changed') from None

    def read(self, pins):
        if pins != self._pins:
            raise DynamoWitnessError('Witness pins differ')
        self._check_table()
        try:
            item = self._client.get_item(TableName=self._table, Key=self._key, ConsistentRead=True)['Item']
            if type(item) is not dict or set(item) != {'pk', 'sk', 'state'} or any(item[k] != v for k, v in self._key.items()):
                raise ValueError('wrong row')
            if type(item['state']) is not dict or set(item['state']) != {'S'}:
                raise ValueError('wrong state')
            value = _decode(item['state']['S'], self._pins)
        except Exception:
            raise DynamoWitnessError('Witness read unavailable') from None
        self._check_table()
        return value

    def compare_and_swap(self, pins, expected, replacement):
        if pins != self._pins:
            raise DynamoWitnessError('Witness pins differ')
        old = _encode(expected, self._pins)
        new = _encode(replacement, self._pins)
        allowed = ((expected.phase == 'sealed' and replacement.phase == 'pending'
                    and replacement.revision == expected.revision and replacement.history_digest == expected.history_digest)
                   or (expected.phase == 'pending' and replacement.phase == 'sealed'
                       and replacement.revision == expected.next_revision))
        if not allowed:
            raise DynamoWitnessError('Invalid witness transition')
        self._check_table()
        try:
            result = self._client.update_item(TableName=self._table, Key=self._key,
                UpdateExpression='SET #state = :replacement',
                ConditionExpression='attribute_exists(#pk) AND attribute_exists(#sk) AND #state = :expected',
                ExpressionAttributeNames={'#pk': 'pk', '#sk': 'sk', '#state': 'state'},
                ExpressionAttributeValues={':expected': {'S': old}, ':replacement': {'S': new}})
            meta = result['ResponseMetadata']
            if (type(meta) is not dict or type(meta.get('HTTPStatusCode')) is not int or meta['HTTPStatusCode'] != 200
                    or type(meta.get('RetryAttempts')) is not int or meta['RetryAttempts'] != 0):
                raise ValueError('ambiguous update')
        except Exception:
            raise DynamoWitnessError('Witness update outcome requires investigation') from None
        self._check_table()
        return True
