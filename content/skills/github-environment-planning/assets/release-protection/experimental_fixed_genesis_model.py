"""Offline-only fixed-genesis model; this is not an AWS initializer.

The model has no network, AWS client, credentials, or production storage.
It illustrates a service accepting exactly one pre-reviewed request and a
serializable two-key conditional insert. It cannot enforce that a real service
uses only that request or that another AWS principal cannot rewrite history.
Real qualification must independently protect service code, credentials, role
assumption, `iam:PassRole`, administration and every write path. If using a
Lambda execution role, evaluate the documented `lambda:SourceFunctionArn`
identity-policy condition and independently test effective access; it is not a
resource-policy condition or proof of quiescence.

All operations in this model use a single in-memory lock. Its results rely on
the externally qualified production authority providing atomic transactions,
authenticated fresh reads, serializable condition checks and no rollback.
"""
import base64
import binascii
import json
import re
import threading

import experimental_history_authority as history


class ModelError(Exception):
    """The offline fixture input or modeled state is invalid."""


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True,
                      allow_nan=False).encode('ascii')


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate field')
        result[key] = value
    return result


def _validate_fixture(request, head, entry):
    """Reject a pinned request that is not exactly the modeled genesis shape."""
    try:
        obj = json.loads(request, object_pairs_hook=_unique,
                         parse_constant=lambda _: (_ for _ in ()).throw(ValueError('invalid constant')))
        if type(obj) is not dict or set(obj) != {'TransactItems'} or _canonical(obj) != request:
            raise ValueError('invalid fixture request')
        items = obj['TransactItems']
        if type(items) is not list or len(items) != 2:
            raise ValueError('expected two conditional puts')
        puts = []
        for item in items:
            if type(item) is not dict or set(item) != {'Put'} or type(item['Put']) is not dict:
                raise ValueError('invalid put')
            put = item['Put']
            if (set(put) != {'TableName', 'Item', 'ConditionExpression', 'ExpressionAttributeNames'}
                    or type(put['TableName']) is not str
                    or not re.fullmatch(r'arn:aws:dynamodb:[a-z0-9-]+:[0-9]{12}:table/[A-Za-z0-9_.-]{3,255}',
                                        put['TableName'])
                    or put['ConditionExpression'] != 'attribute_not_exists(#pk) AND attribute_not_exists(#sk)'
                    or put['ExpressionAttributeNames'] != {'#pk': 'pk', '#sk': 'sk'}
                    or type(put['Item']) is not dict):
                raise ValueError('invalid conditional put')
            puts.append(put)
        h, e = puts[0]['Item'], puts[1]['Item']
        if (puts[0]['TableName'] != puts[1]['TableName']
                or set(h) != {'pk', 'sk', 'revision'} or set(e) != {'pk', 'sk', 'data'}
                or h['sk'] != {'S': 'head'} or e['sk'] != {'S': 'entry#00000000000000000000'}
                or h['revision'] != {'N': '1'} or h['pk'] != e['pk']
                or type(h['pk']) is not dict or set(h['pk']) != {'S'}
                or type(h['pk']['S']) is not str or not re.fullmatch(r'issue-868#[0-9a-f]{64}', h['pk']['S'])
                or type(e['data']) is not dict or set(e['data']) != {'B'}
                or type(e['data']['B']) is not str or _canonical(h) != head or _canonical(e) != entry):
            raise ValueError('invalid genesis rows')
        encoded = e['data']['B']
        decoded = base64.b64decode(encoded, validate=True)
        if base64.b64encode(decoded).decode('ascii') != encoded:
            raise ValueError('noncanonical binary')
        record, recovery = history._decode(decoded, 0, '0' * 64)
        if record.phase != 'settled' or record.generation != 0 or recovery is not None:
            raise ValueError('invalid genesis record')
    except (ValueError, TypeError, KeyError, UnicodeError, binascii.Error, history.HistoryError):
        raise ModelError('Invalid pinned genesis fixture') from None


class FixedGenesisModel:
    """Model one immutable, pre-reviewed request against two absent rows.

    Request and row bytes are inert fixture data. The model exposes no API for
    changing the pinned values or resetting state. The trusted service is
    assumed to use this same fixed request for every invocation; it must never
    accept arbitrary transactions or expose its storage credentials.
    """

    def __init__(self, request, head, entry):
        if any(type(value) is not bytes or not 0 < len(value) <= 8192
               for value in (request, head, entry)):
            raise ModelError('Fixture values must be bounded nonempty bytes')
        _validate_fixture(request, head, entry)
        self._request, self._head, self._entry = request, head, entry
        self._lock = threading.Lock()
        self._rows = {}

    def submit(self, request):
        """Accept only the exact pinned request and insert both rows atomically.

        `False` represents a failed absence condition, not evidence about why
        it failed. A transport error is always ambiguous; do not automatically
        retry a real request or treat a lost reply as proof of non-commit.
        """
        if type(request) is not bytes or request != self._request:
            raise ModelError('Request differs from the pinned fixture')
        with self._lock:
            if 'head' in self._rows or 'entry0' in self._rows:
                return False
            self._rows.update({'head': self._head, 'entry0': self._entry})
            return True

    def observe_genesis(self):
        """Atomically recognize an exact pair; all other observations block.

        A real implementation needs an independently authenticated atomic
        read, identity binding, current-history verification, and provenance.
        This pair alone cannot prove the absence of other rows or a rollback.
        """
        with self._lock:
            return (self._rows.get('head') == self._head
                    and self._rows.get('entry0') == self._entry)

    def advance_fixture(self, next_head, next_entry):
        """Simulate one later journal transition without a reset operation."""
        if any(type(value) is not bytes or not value for value in (next_head, next_entry)):
            raise ModelError('Invalid fixture transition')
        with self._lock:
            if (self._rows.get('head') != self._head or self._rows.get('entry0') != self._entry
                    or 'entry1' in self._rows):
                raise ModelError('Fixture genesis unavailable or already advanced')
            self._rows['head'] = next_head
            self._rows['entry1'] = next_entry

    def fixture_rows(self):
        """Return a copy for offline assertions, not an independent proof."""
        with self._lock:
            return dict(self._rows)
