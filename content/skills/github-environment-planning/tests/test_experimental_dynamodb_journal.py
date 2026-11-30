from pathlib import Path
import sys
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release-protection'))
import experimental_dynamodb_journal as dynamo
import experimental_checkpoint as checkpoint
import experimental_history_authority as history


ARN = 'arn:aws:dynamodb:us-east-1:123456789012:table/example'
TABLE_ID = '00000000-0000-0000-0000-000000000001'
DOMAIN = 'a' * 64


class FakeClient:
    """Simulates conditional transactions, not DynamoDB or its durability."""
    def __init__(self):
        self.lock = threading.RLock()
        self.table_id = TABLE_ID
        self.entries = []
        self.revision = 1
        self.partition = None
        self.write_calls = 0
        self.fail_before = False
        self.fail_after = False
        self.after_query = None
        self.query_count = 0

    def describe_table(self, **kwargs):
        return {'Table': {'TableArn': ARN, 'TableId': self.table_id, 'TableStatus': 'ACTIVE',
                          'KeySchema': [{'AttributeName': 'pk', 'KeyType': 'HASH'},
                                        {'AttributeName': 'sk', 'KeyType': 'RANGE'}],
                          'AttributeDefinitions': [{'AttributeName': 'pk', 'AttributeType': 'S'},
                                                   {'AttributeName': 'sk', 'AttributeType': 'S'}]}}

    def get_item(self, **kwargs):
        if not kwargs.get('ConsistentRead'):
            raise AssertionError('read must be strong')
        with self.lock:
            return {'Item': {**kwargs['Key'], 'revision': {'N': str(self.revision)}}}

    def query(self, **kwargs):
        if not kwargs.get('ConsistentRead'):
            raise AssertionError('query must be strong')
        with self.lock:
            self.query_count += 1
            cursor = kwargs.get('ExclusiveStartKey')
            start = int(cursor['sk']['S'].split('#')[1]) + 1 if cursor else 0
            end = min(start + 2, len(self.entries))
            items = [{**self._key(i), 'data': {'B': entry}} for i, entry in enumerate(self.entries[start:end], start)]
            response = {'Items': items}
            if end < len(self.entries):
                response['LastEvaluatedKey'] = self._key(end - 1)
            if self.after_query:
                self.after_query(self)
                self.after_query = None
            return response

    def _key(self, i):
        return {'pk': {'S': self.partition}, 'sk': {'S': dynamo._entry_key(i)}}

    def transact_write_items(self, **kwargs):
        with self.lock:
            self.write_calls += 1
            if self.fail_before:
                raise OSError('transport failure before request')
            put, update = kwargs['TransactItems']
            if (len(kwargs['TransactItems']) != 2 or 'attribute_not_exists' not in put['Put']['ConditionExpression']
                    or update['Update']['ConditionExpression'] != '#revision = :expected'):
                raise AssertionError('unsafe transaction')
            expected = int(update['Update']['ExpressionAttributeValues'][':expected']['N'])
            if expected != self.revision or len(self.entries) != self.revision:
                raise RuntimeError('transaction canceled')
            assert put['Put']['Item']['sk']['S'] == dynamo._entry_key(expected)
            assert int(update['Update']['ExpressionAttributeValues'][':next']['N']) == expected + 1
            self.entries.append(put['Put']['Item']['data']['B'])
            self.revision += 1
            if self.fail_after:
                raise OSError('lost response after commit')
            return {'ResponseMetadata': {'HTTPStatusCode': 200, 'RetryAttempts': 0}}


class DynamoJournalTests(unittest.TestCase):
    def setUp(self):
        self.client = FakeClient()
        self.journal = dynamo.DynamoJournal(self.client, table_arn=ARN, table_id=TABLE_ID,
                                           region='us-east-1', incarnation='b' * 64,
                                           domain=DOMAIN, repository_id=101, max_entries=10)
        self.client.partition = self.journal._partition
        genesis = history.enrollment_entry(checkpoint.Record(DOMAIN, 0, 'settled', 'd' * 64))
        self.client.entries = [genesis]

    def test_history_authority_roundtrip_uses_conditional_transaction_and_pagination(self):
        authority = history.HistoryAuthority(self.journal, DOMAIN, repository_id=101, max_entries=10)
        start = authority.read()
        target = checkpoint.Target('callback', 101, 'release', 'approve', 42, 1, 5, 6)
        intent = checkpoint.Record(DOMAIN, 1, 'intent', start.digest, 'a' * 32, target)
        self.assertTrue(authority.compare_and_swap(start, intent))
        self.assertEqual(authority.records(), (start, intent))
        self.assertEqual(self.client.write_calls, 1)
        self.assertGreaterEqual(self.client.query_count, 2)

    def test_missing_or_truncated_history_is_never_enrolled_automatically(self):
        self.client.entries = []
        with self.assertRaises(dynamo.JournalError):
            self.journal.read()
        self.assertEqual(self.client.write_calls, 0)

    def test_missing_extra_and_reordered_rows_are_rejected(self):
        self.client.entries = [b'zero', b'one', b'two']
        self.client.revision = 2
        with self.assertRaises(dynamo.JournalError):
            self.journal.read()
        self.client.revision = 4
        with self.assertRaises(dynamo.JournalError):
            self.journal.read()
        self.client.revision = 3
        original = self.client.query
        def reorder(**kwargs):
            page = original(**kwargs)
            if page['Items']:
                page['Items'][0]['sk']['S'] = dynamo._entry_key(99)
            return page
        self.client.query = reorder
        with self.assertRaises(dynamo.JournalError):
            self.journal.read()

    def test_concurrent_append_during_query_is_rejected(self):
        self.client.after_query = lambda _: self.journal.append(1, b'next')
        with self.assertRaises(dynamo.JournalError):
            self.journal.read()
        self.assertEqual(self.client.revision, 2)

    def test_ambiguous_and_stale_transactions_never_retry(self):
        self.client.fail_after = True
        with self.assertRaises(dynamo.JournalError):
            self.journal.append(1, b'one')
        self.assertEqual((self.client.write_calls, self.client.revision), (1, 2))
        self.client.fail_after = False
        with self.assertRaises(dynamo.JournalError):
            self.journal.append(1, b'one')
        self.assertEqual((self.client.write_calls, self.client.revision), (2, 2))

    def test_two_competing_transactions_have_only_one_winner(self):
        barrier = threading.Barrier(2)
        outcomes = []
        def attempt(entry):
            barrier.wait(timeout=5)
            try:
                self.journal.append(1, entry)
                outcomes.append('appended')
            except dynamo.JournalError:
                outcomes.append('blocked')
        threads = [threading.Thread(target=attempt, args=(entry,)) for entry in (b'one', b'two')]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(5)
            self.assertFalse(thread.is_alive())
        self.assertCountEqual(outcomes, ['appended', 'blocked'])
        self.assertEqual(self.client.revision, 2)

    def test_absent_failure_never_retries_and_sanitizes_provider_error(self):
        self.client.fail_before = True
        with self.assertRaises(dynamo.JournalError) as caught:
            self.journal.append(1, b'sensitive-sample')
        self.assertNotIn('transport failure', str(caught.exception))
        self.assertEqual((self.client.write_calls, self.client.revision), (1, 1))

    def test_missing_or_malformed_write_metadata_is_ambiguous(self):
        original = self.client.transact_write_items
        def incomplete(**kwargs):
            original(**kwargs)
            return {'ResponseMetadata': {'HTTPStatusCode': 200}}
        self.client.transact_write_items = incomplete
        with self.assertRaises(dynamo.JournalError):
            self.journal.append(1, b'one')
        self.assertEqual((self.client.write_calls, self.client.revision), (1, 2))

    def test_malformed_nested_head_attribute_is_rejected(self):
        original = self.client.get_item
        def malformed(**kwargs):
            response = original(**kwargs)
            response['Item']['revision']['S'] = 'unexpected'
            return response
        self.client.get_item = malformed
        with self.assertRaises(dynamo.JournalError):
            self.journal.read()

    def test_unexpected_table_identity_and_global_replica_block(self):
        self.client.table_id = '00000000-0000-0000-0000-000000000002'
        with self.assertRaises(dynamo.JournalError):
            self.journal.append(1, b'new')
        self.assertEqual(self.client.write_calls, 0)
        self.client.table_id = TABLE_ID
        original = self.client.describe_table
        def replicated(**kwargs):
            response = original(**kwargs)
            response['Table']['Replicas'] = [{'RegionName': 'us-west-2'}]
            return response
        self.client.describe_table = replicated
        with self.assertRaises(dynamo.JournalError):
            self.journal.read()

    def test_bad_cursor_and_missing_page_are_rejected(self):
        self.client.entries = [b'zero', b'one', b'two']
        self.client.revision = 3
        original = self.client.query
        def bad(**kwargs):
            page = original(**kwargs)
            page['LastEvaluatedKey'] = self.client._key(0)
            return page
        self.client.query = bad
        with self.assertRaises(dynamo.JournalError):
            self.journal.read()

    def test_empty_terminal_cursor_requires_complete_history(self):
        original = self.client.query
        def empty_terminal(**kwargs):
            page = original(**kwargs)
            page['LastEvaluatedKey'] = {}
            return page
        self.client.query = empty_terminal
        self.assertEqual(self.journal.read(), (1, tuple(self.client.entries)))
        self.client.entries = [b'zero', b'one', b'two']
        self.client.revision = 3
        with self.assertRaises(dynamo.JournalError):
            self.journal.read()

    def test_partition_pins_incarnation_and_domain(self):
        other = dynamo.DynamoJournal(self.client, table_arn=ARN, table_id=TABLE_ID,
                                     region='us-east-1', incarnation='c' * 64,
                                     domain=DOMAIN, repository_id=101)
        self.assertNotEqual(other._partition, self.journal._partition)
        with self.assertRaises(dynamo.JournalError):
            dynamo.DynamoJournal(self.client, table_arn=ARN, table_id=TABLE_ID,
                                 region='us-east-1', incarnation='b' * 64,
                                 domain=DOMAIN, repository_id=True)


if __name__ == '__main__':
    unittest.main()
