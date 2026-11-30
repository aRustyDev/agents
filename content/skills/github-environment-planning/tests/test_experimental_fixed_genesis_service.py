import dataclasses
from pathlib import Path
import sys
import unittest

ASSETS = Path(__file__).resolve().parents[1] / 'assets/release-protection'
sys.path.insert(0, str(ASSETS))
import experimental_checkpoint as checkpoint
import experimental_history_authority as history
import experimental_fixed_genesis_service as genesis
import test_experimental_dynamodb_journal as fixture


class AtomicReadClient(fixture.FakeClient):
    """Deterministic test client; it offers no AWS identity or durability."""
    def __init__(self):
        super().__init__()
        self.atomic_reads = []
        self.response_override = None
        self.after_atomic_read = None

    def transact_get_items(self, **kwargs):
        self.atomic_reads.append(kwargs)
        if self.response_override is not None:
            return self.response_override
        with self.lock:
            items = kwargs['TransactItems']
            assert len(items) == 2
            head_key, entry_key = (item['Get']['Key'] for item in items)
            responses = [
                {'Item': {**head_key, 'revision': {'N': str(self.revision)}}},
                {'Item': {**entry_key, 'data': {'B': self.entries[0]}}} if self.entries else {},
            ]
            if self.after_atomic_read:
                callback, self.after_atomic_read = self.after_atomic_read, None
                callback(self)
            return {'Responses': responses, 'ResponseMetadata': {'HTTPStatusCode': 200, 'RetryAttempts': 0}}


class FixedGenesisServiceTests(unittest.TestCase):
    def setUp(self):
        self.pins = genesis.GenesisPins(fixture.ARN, fixture.TABLE_ID, 'us-east-1', 'b' * 64,
                                       fixture.DOMAIN, 101, 'd' * 64)
        self.client = AtomicReadClient()
        self.service = genesis.FixedGenesisService(self.pins, self.client)
        self.client.partition = self.service._journal._partition
        self.client.entries = [history.enrollment_entry(checkpoint.Record(fixture.DOMAIN, 0, 'settled', 'd' * 64))]

    def test_request_is_derived_from_pins_and_cannot_be_mutated(self):
        request = self.service.request_for_review()
        self.assertEqual(set(request), {'TransactItems'})
        first, second = (x['Put'] for x in request['TransactItems'])
        self.assertEqual(first['TableName'], self.pins.table_arn)
        self.assertEqual(second['TableName'], self.pins.table_arn)
        self.assertEqual(first['Item']['sk'], {'S': 'head'})
        self.assertEqual(second['Item']['sk'], {'S': 'entry#00000000000000000000'})
        for part in (first, second):
            self.assertEqual(part['ConditionExpression'], 'attribute_not_exists(#pk) AND attribute_not_exists(#sk)')
            self.assertEqual(part['ExpressionAttributeNames'], {'#pk': 'pk', '#sk': 'sk'})
        first['Item']['revision']['N'] = '999'
        self.assertEqual(self.service.request_for_review()['TransactItems'][0]['Put']['Item']['revision'], {'N': '1'})
        self.assertEqual(self.client.write_calls, 0)

    def test_enrollment_is_disabled_even_for_missing_state(self):
        self.client.entries = []
        with self.assertRaises(genesis.GenesisError):
            self.service.enroll()
        with self.assertRaises(genesis.GenesisError):
            self.service.observe_exact_genesis()
        self.assertEqual(self.client.write_calls, 0)

    def test_exact_atomic_pair_and_complete_history_observe(self):
        self.assertTrue(self.service.observe_exact_genesis())
        requested = self.client.atomic_reads[0]['TransactItems']
        self.assertEqual(len(requested), 2)
        self.assertEqual([x['Get']['Key']['sk']['S'] for x in requested],
                         ['head', 'entry#00000000000000000000'])
        self.assertTrue(all(x['Get']['TableName'] == self.pins.table_arn for x in requested))
        self.assertEqual(self.client.write_calls, 0)

    def test_missing_changed_extra_or_advanced_history_denied(self):
        for change in ('missing', 'changed', 'extra', 'advanced'):
            with self.subTest(change=change):
                self.setUp()
                if change == 'missing': self.client.entries = []
                elif change == 'changed': self.client.entries = [b'other']
                elif change == 'extra': self.client.entries.append(b'extra')
                else:
                    self.client.entries.append(b'next')
                    self.client.revision = 2
                with self.assertRaises(genesis.GenesisError):
                    self.service.observe_exact_genesis()
                self.assertEqual(self.client.write_calls, 0)

    def test_advance_between_atomic_pair_and_history_denied(self):
        def advance(client):
            client.revision = 2
            client.entries.append(b'later')
        self.client.after_atomic_read = advance
        with self.assertRaises(genesis.GenesisError):
            self.service.observe_exact_genesis()

    def test_cached_success_cannot_establish_current_genesis_after_advance(self):
        # A stale exact-pair reply cannot replace the separate current-history
        # check. Cached write success is never supplied to this read-only API.
        keys = (self.service._journal._key('head'), self.service._journal._key('entry#00000000000000000000'))
        cached_pair = self.client.transact_get_items(TransactItems=[
            {'Get': {'TableName': self.pins.table_arn, 'Key': key}} for key in keys])
        self.client.revision = 2
        self.client.entries.append(b'later')
        self.client.response_override = cached_pair
        with self.assertRaises(genesis.GenesisError):
            self.service.observe_exact_genesis()
        with self.assertRaises(genesis.GenesisError):
            self.service.enroll()

    def test_malformed_or_retried_observation_fails_closed(self):
        for response in (None, {}, {'Responses': [], 'ResponseMetadata': {'HTTPStatusCode': 200}},
                         {'Responses': [], 'ResponseMetadata': {'HTTPStatusCode': 200, 'RetryAttempts': 1}},
                         {'Responses': [], 'ResponseMetadata': {'HTTPStatusCode': True, 'RetryAttempts': 0}}):
            with self.subTest(response=response):
                self.client.response_override = response if response is not None else {}
                with self.assertRaises(genesis.GenesisError):
                    self.service.observe_exact_genesis()
                self.assertEqual(self.client.write_calls, 0)

    def test_wrong_table_or_pins_are_rejected(self):
        self.client.table_id = '00000000-0000-0000-0000-000000000002'
        with self.assertRaises(genesis.GenesisError):
            self.service.observe_exact_genesis()
        for pins in (dataclasses.replace(self.pins, snapshot_digest='not-a-digest'),
                     dataclasses.replace(self.pins, repository_id=True),
                     dataclasses.replace(self.pins, table_id='invalid')):
            with self.subTest(pins=pins), self.assertRaises(genesis.GenesisError):
                genesis.FixedGenesisService(pins, self.client)


if __name__ == '__main__':
    unittest.main()
