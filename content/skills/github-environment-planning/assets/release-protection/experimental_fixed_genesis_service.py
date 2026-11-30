"""Experimental fixed-genesis request construction and read-only observation.

This module is not an initializer, authorization service, or recovery fence.
It never calls a write API: ``enroll`` always denies, including if state is
missing. A separately reviewed enrollment service must authenticate callers,
enforce the exact request and independently protect code, configuration,
credentials, table lifecycle, and all other write paths before deployment.

The observer relies on a trusted, authenticated, non-retrying DynamoDB client
and independently pinned table identity. DescribeTable checks cannot prevent
replacement between requests. Even an exact atomic pair and a complete current
journal read cannot prove provider freshness or exclude an administrator
restoring, replacing, or modifying the table. No release key is read or stored.
"""
from dataclasses import dataclass
import re

import experimental_checkpoint as checkpoint
import experimental_dynamodb_journal as dynamo
import experimental_history_authority as history


class GenesisError(RuntimeError):
    """Genesis configuration, observation or authorization is unavailable."""


@dataclass(frozen=True)
class GenesisPins:
    table_arn: str
    table_id: str
    region: str
    incarnation: str
    domain: str
    repository_id: int
    snapshot_digest: str


class FixedGenesisService:
    """Construct a fixed initial transaction and observe it, without writing.

    Pins must come from separately reviewed, rollback-protected configuration.
    The injected client is a separately trusted dependency, not an IAM check.
    Creating this object never probes the table or creates an AWS client.
    """
    def __init__(self, pins: GenesisPins, client):
        if (type(pins) is not GenesisPins or type(pins.snapshot_digest) is not str
                or not re.fullmatch(r'[0-9a-f]{64}', pins.snapshot_digest)):
            raise GenesisError('Invalid pinned genesis configuration')
        try:
            self._journal = dynamo.DynamoJournal(
                client, table_arn=pins.table_arn, table_id=pins.table_id,
                region=pins.region, incarnation=pins.incarnation, domain=pins.domain,
                repository_id=pins.repository_id)
            self._record = checkpoint.Record(pins.domain, 0, 'settled', pins.snapshot_digest)
            self._genesis = history.enrollment_entry(self._record)
        except Exception:
            raise GenesisError('Invalid pinned genesis configuration') from None
        self._pins, self._client = pins, client

    def request_for_review(self):
        """Return a new description of the two exact conditional puts.

        This is a review artifact, not permission or an operation to execute.
        All keys and values derive solely from separately pinned configuration.
        """
        journal = self._journal
        head = {**journal._key('head'), 'revision': {'N': '1'}}
        entry = {**journal._key(dynamo._entry_key(0)), 'data': {'B': self._genesis}}
        def put(item):
            return {'Put': {'TableName': self._pins.table_arn, 'Item': item,
                            'ConditionExpression': 'attribute_not_exists(#pk) AND attribute_not_exists(#sk)',
                            'ExpressionAttributeNames': {'#pk': 'pk', '#sk': 'sk'}}}
        return {'TransactItems': [put(head), put(entry)]}

    def enroll(self):
        """Deny writes until a separately qualified enrollment boundary exists."""
        raise GenesisError('Genesis enrollment is not enabled')

    def observe_exact_genesis(self):
        """Read both genesis rows atomically and compare current journal state.

        This read-only check rejects missing, partial, changed, advanced or
        incomplete journal history. It does not inspect unrelated sort keys.
        It is an observation at a point in time, not proof of exclusive access,
        provider freshness, provenance, or quiescence. A failed or ambiguous
        prior enrollment must not be retried based on it.
        """
        try:
            self._journal._check_table()
            keys = (self._journal._key('head'), self._journal._key(dynamo._entry_key(0)))
            response = self._client.transact_get_items(
                TransactItems=[{'Get': {'TableName': self._pins.table_arn, 'Key': key}} for key in keys])
            if (type(response) is not dict or type(response.get('ResponseMetadata')) is not dict
                    or type(response['ResponseMetadata'].get('HTTPStatusCode')) is not int
                    or response['ResponseMetadata']['HTTPStatusCode'] != 200
                    or type(response['ResponseMetadata'].get('RetryAttempts')) is not int
                    or response['ResponseMetadata']['RetryAttempts'] != 0):
                raise GenesisError('Atomic observation unavailable')
            expected = [
                {'Item': {**keys[0], 'revision': {'N': '1'}}},
                {'Item': {**keys[1], 'data': {'B': self._genesis}}},
            ]
            if response.get('Responses') != expected:
                raise GenesisError('Genesis pair differs or is absent')
            authority = history.HistoryAuthority(self._journal, self._pins.domain,
                                                 repository_id=self._pins.repository_id)
            if authority.records() != (self._record,):
                raise GenesisError('Journal is not at exact genesis')
            self._journal._check_table()
            return True
        except Exception:
            raise GenesisError('Genesis observation unavailable or unqualified') from None
