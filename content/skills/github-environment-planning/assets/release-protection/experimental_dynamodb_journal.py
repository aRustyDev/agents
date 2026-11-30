"""Experimental DynamoDB journal for the checkpoint authority; not a fence.

This adapter uses a single regional DynamoDB table, consistently reads its head
and entries, and conditionally appends one entry and advances the head in one
transaction. It does not create a table, enroll genesis, authenticate callers,
or prove retention, trusted recovery, or GitHub fencing. Raw table write access
can bypass every condition below; run this only inside a separately protected
authority service with exclusive data-plane write access. Protect control-plane
administration, backups and restoration independently. DynamoDB is not WORM.

All clients and administrators must prevent rollback, deletion, replacement,
unconditional edits and geo-replica failover. The table identity and the pinned
configuration must survive host and provider recovery independently. Two head
reads detect normal concurrent appends, but do not detect a maliciously reset
head or journal, a replayed provider response, or an administrative rollback.
DescribeTable checks cannot prevent table replacement between a check and a
data-plane request. DynamoDB backups and exports can contain only part of
recent multi-item transactions; do not restore them as an authoritative head
without independently establishing the complete latest history.
The supplied client is trusted and must use a pinned regional HTTPS endpoint,
verified TLS and exactly one total request attempt, with no SDK/proxy retries.
"""
from __future__ import annotations

import hashlib
import json
import re
import uuid


class JournalError(RuntimeError):
    """The DynamoDB journal response or operation is unavailable or uncertain."""


def make_client(region: str):
    """Construct a boto3 client with regional HTTPS and all SDK retries disabled.

    boto3/botocore are optional deployment dependencies and are not bundled.
    Credential, proxy, TLS and SDK integrity are independently trusted. Creating
    this client may use the environment's AWS credential provider chain.
    """
    if type(region) is not str or not re.fullmatch(r'[a-z]{2}(?:-gov)?-[a-z]+-[0-9]+', region):
        raise JournalError('Invalid region')
    try:
        import boto3
        from botocore.config import Config
        return boto3.client('dynamodb', region_name=region,
                            endpoint_url=f'https://dynamodb.{region}.amazonaws.com',
                            verify=True, config=Config(retries={'mode': 'standard', 'total_max_attempts': 1},
                                                       connect_timeout=5, read_timeout=10))
    except Exception:
        raise JournalError('DynamoDB client unavailable') from None


def _entry_key(index):
    return f'entry#{index:020d}'


class DynamoJournal:
    """Single-region transactional append/read, with no implicit enrollment.

    The independently protected table must have string HASH key ``pk`` and
    string RANGE key ``sk``. A separately reviewed initial enrollment must
    atomically insert exactly one head row (``sk=head``, ``revision=1``) and
    one entry row (index 0), conditioned on both rows being absent. It must
    never be used to replace a previously enrolled or restored journal.
    The concrete history and its schema are validated by HistoryAuthority.
    A failed or ambiguous request always raises; this adapter never retries or
    turns a transaction exception into a stale-revision result.
    """
    def __init__(self, client, *, table_arn, table_id, region, incarnation,
                 domain, repository_id, max_entries=10000):
        if (type(region) is not str or not re.fullmatch(r'[a-z]{2}(?:-gov)?-[a-z]+-[0-9]+', region)
                or type(table_arn) is not str
                or not re.fullmatch(rf'arn:aws:dynamodb:{re.escape(region)}:[0-9]{{12}}:table/[A-Za-z0-9_.-]{{3,255}}', table_arn)
                or type(table_id) is not str or not re.fullmatch(r'[a-f0-9-]{36}', table_id)
                or type(incarnation) is not str or not re.fullmatch(r'[a-f0-9]{64}', incarnation)
                or type(domain) is not str or not re.fullmatch(r'[a-f0-9]{64}', domain)
                or type(repository_id) is not int or not 0 < repository_id < 2**63
                or type(max_entries) is not int or not 3 <= max_entries <= 100000):
            raise JournalError('Invalid pinned journal identity')
        self._client = client
        self._table = table_arn
        self._table_id = table_id
        self._max_entries = max_entries
        identity = json.dumps([table_arn, table_id, incarnation, domain, repository_id],
                              separators=(',', ':'), ensure_ascii=True).encode('ascii')
        self._partition = 'issue-868#' + hashlib.sha256(b'issue-868/dynamo/v1\0' + identity).hexdigest()

    def _key(self, sort):
        return {'pk': {'S': self._partition}, 'sk': {'S': sort}}

    def _check_table(self):
        try:
            response = self._client.describe_table(TableName=self._table)
            table = response['Table']
            if (table['TableArn'] != self._table or table['TableId'] != self._table_id
                    or table['TableStatus'] != 'ACTIVE' or table.get('Replicas')
                    or table.get('GlobalTableVersion')
                    or table['KeySchema'] != [{'AttributeName': 'pk', 'KeyType': 'HASH'},
                                              {'AttributeName': 'sk', 'KeyType': 'RANGE'}]
                    or {(x['AttributeName'], x['AttributeType']) for x in table['AttributeDefinitions']}
                       != {('pk', 'S'), ('sk', 'S')}):
                raise ValueError('wrong table')
        except Exception:
            raise JournalError('Pinned table is unavailable or changed') from None

    def _head(self):
        try:
            response = self._client.get_item(TableName=self._table, Key=self._key('head'), ConsistentRead=True)
            item = response['Item']
            if set(item) != {'pk', 'sk', 'revision'} or item['pk'] != {'S': self._partition} or item['sk'] != {'S': 'head'}:
                raise ValueError('invalid head')
            if type(item['revision']) is not dict or set(item['revision']) != {'N'}:
                raise ValueError('invalid revision attribute')
            raw = item['revision']['N']
            if (type(raw) is not str or not re.fullmatch(r'[1-9][0-9]*', raw)
                    or not 1 <= int(raw) <= self._max_entries):
                raise ValueError('invalid revision')
            return int(raw)
        except Exception:
            raise JournalError('Journal head unavailable or invalid') from None

    def read(self):
        """Read a bounded current complete history; any inconsistency blocks."""
        self._check_table()
        head = self._head()
        entries = []
        cursor = None
        try:
            while True:
                args = {'TableName': self._table, 'ConsistentRead': True,
                        'KeyConditionExpression': '#pk = :pk AND begins_with(#sk, :entry)',
                        'ExpressionAttributeNames': {'#pk': 'pk', '#sk': 'sk'},
                        'ExpressionAttributeValues': {':pk': {'S': self._partition}, ':entry': {'S': 'entry#'}},
                        'Limit': min(100, self._max_entries + 1), 'ScanIndexForward': True}
                if cursor is not None:
                    args['ExclusiveStartKey'] = cursor
                page = self._client.query(**args)
                items = page['Items']
                if type(items) is not list or len(items) > args['Limit']:
                    raise ValueError('invalid page')
                for item in items:
                    if (type(item) is not dict or set(item) != {'pk', 'sk', 'data'}
                            or item['pk'] != {'S': self._partition}
                            or item['sk'] != {'S': _entry_key(len(entries))}
                            or type(item['data']) is not dict or set(item['data']) != {'B'}
                            or type(item['data']['B']) is not bytes or not 0 < len(item['data']['B']) <= 2048):
                        raise ValueError('invalid entry')
                    entries.append(item['data']['B'])
                    if len(entries) > head:
                        raise ValueError('extra entry')
                next_cursor = page.get('LastEvaluatedKey')
                if next_cursor is None or next_cursor == {}:
                    break
                if not items or next_cursor != self._key(_entry_key(len(entries) - 1)) or next_cursor == cursor:
                    raise ValueError('invalid cursor')
                cursor = next_cursor
            if len(entries) != head:
                raise ValueError('truncated history')
        except Exception:
            raise JournalError('Journal history unavailable or invalid') from None
        if self._head() != head:
            raise JournalError('Journal changed during history read')
        self._check_table()
        return head, tuple(entries)

    def append(self, expected_revision, entry):
        """Append once under an exact head condition; uncertain writes raise."""
        if (type(expected_revision) is not int or not 1 <= expected_revision < self._max_entries
                or type(entry) is not bytes or not 0 < len(entry) <= 2048):
            raise JournalError('Invalid append')
        self._check_table()
        try:
            response = self._client.transact_write_items(
                ClientRequestToken=str(uuid.uuid4()),
                TransactItems=[
                    {'Put': {'TableName': self._table,
                             'Item': {**self._key(_entry_key(expected_revision)), 'data': {'B': entry}},
                             'ConditionExpression': 'attribute_not_exists(#pk) AND attribute_not_exists(#sk)',
                             'ExpressionAttributeNames': {'#pk': 'pk', '#sk': 'sk'}}},
                    {'Update': {'TableName': self._table, 'Key': self._key('head'),
                                'UpdateExpression': 'SET #revision = :next',
                                'ConditionExpression': '#revision = :expected',
                                'ExpressionAttributeNames': {'#revision': 'revision'},
                                'ExpressionAttributeValues': {':next': {'N': str(expected_revision + 1)},
                                                              ':expected': {'N': str(expected_revision)}}}}])
            if (type(response) is not dict or type(response.get('ResponseMetadata')) is not dict
                    or type(response['ResponseMetadata'].get('HTTPStatusCode')) is not int
                    or response['ResponseMetadata']['HTTPStatusCode'] != 200
                    or type(response['ResponseMetadata'].get('RetryAttempts')) is not int
                    or response['ResponseMetadata']['RetryAttempts'] != 0):
                raise ValueError('invalid transaction response')
        except Exception:
            raise JournalError('Journal append outcome requires investigation') from None
        self._check_table()
        return True
