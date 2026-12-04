import copy
import importlib.util
from pathlib import Path
import sys
import unittest

ASSETS = Path(__file__).resolve().parents[1] / 'assets/release-protection'
spec = importlib.util.spec_from_file_location('fixture_reader', ASSETS / 'infrastructure/verify_synthetic_genesis.py')
reader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reader)
sys.path.insert(0, str(ASSETS))
import experimental_fixed_genesis_service as genesis

ACCOUNT = '123456789012'
ROLE_ID = 'AROA1234567890123456'
TABLE = f'arn:aws:dynamodb:us-east-1:{ACCOUNT}:table/issue-868-test'
TABLE_ID = '00000000-0000-0000-0000-000000000001'
META = {'ResponseMetadata': {'HTTPStatusCode': 200, 'RetryAttempts': 0}}


class Client:
    def __init__(self):
        self.rows = reader._expected(TABLE, TABLE_ID)
        self.identity = {'Account': ACCOUNT, 'UserId': ROLE_ID + ':session', **META}
        self.table = {'TableArn': TABLE, 'TableId': TABLE_ID, 'TableStatus': 'ACTIVE',
                      'KeySchema': [{'AttributeName': 'pk', 'KeyType': 'HASH'},
                                    {'AttributeName': 'sk', 'KeyType': 'RANGE'}],
                      'AttributeDefinitions': [{'AttributeName': 'pk', 'AttributeType': 'S'},
                                               {'AttributeName': 'sk', 'AttributeType': 'S'}]}
        self.describe_count = 0
        self.changed_table = False
        self.pair_override = None
        self.pages = None
        self.calls = []

    def get_caller_identity(self):
        return self.identity

    def describe_table(self, **kwargs):
        self.calls.append(('describe', kwargs))
        self.describe_count += 1
        table = copy.deepcopy(self.table)
        if self.changed_table and self.describe_count == 2:
            table['TableId'] = '00000000-0000-0000-0000-000000000002'
        return {'Table': table, **META}

    def transact_get_items(self, **kwargs):
        self.calls.append(('pair', kwargs))
        return {'Responses': self.pair_override if self.pair_override is not None
                else [{'Item': row} for row in self.rows[:2]], **META}

    def scan(self, **kwargs):
        self.calls.append(('scan', kwargs))
        return self.pages.pop(0) if self.pages is not None else {'Items': self.rows, **META}


class SyntheticReaderTests(unittest.TestCase):
    def setUp(self):
        self.client = Client()

    def verify(self):
        return reader.verify(self.client, self.client, account=ACCOUNT, reader_role_id=ROLE_ID,
                             initializer_role_id='AROA9999999999999999',
                             table_arn=TABLE, table_id=TABLE_ID, region='us-east-1')

    def test_exact_current_rows_and_consistent_full_table_scan(self):
        self.assertTrue(self.verify())
        scan = next(args for name, args in self.client.calls if name == 'scan')
        self.assertEqual(scan, {'TableName': TABLE, 'ConsistentRead': True, 'Limit': 3})

    def test_separate_expected_bytes_match_the_fixture_transaction(self):
        service = genesis.FixedGenesisService(genesis.GenesisPins(
            TABLE, TABLE_ID, 'us-east-1', 'b' * 64, 'a' * 64, 1, 'c' * 64), None)
        self.assertEqual(reader._expected(TABLE, TABLE_ID),
                         [item['Put']['Item'] for item in service.request_for_review()['TransactItems']])

    def test_same_reader_and_initializer_role_is_rejected(self):
        with self.assertRaises(reader.VerificationError):
            reader.verify(self.client, self.client, account=ACCOUNT, reader_role_id=ROLE_ID,
                          initializer_role_id=ROLE_ID, table_arn=TABLE, table_id=TABLE_ID, region='us-east-1')
        self.assertEqual(self.client.calls, [])

    def test_distinct_identity_and_pinned_table_required(self):
        for change in ('account', 'role', 'initial_table', 'replaced', 'replica'):
            with self.subTest(change=change):
                self.setUp()
                if change == 'account': self.client.identity['Account'] = '000000000000'
                elif change == 'role': self.client.identity['UserId'] = 'AROADIFFERENT1234:session'
                elif change == 'initial_table': self.client.table['TableId'] = '00000000-0000-0000-0000-000000000002'
                elif change == 'replaced': self.client.changed_table = True
                else: self.client.table['Replicas'] = [{'RegionName': 'us-west-2'}]
                with self.assertRaises(reader.VerificationError): self.verify()

    def test_missing_modified_or_unexpected_rows_fail_closed(self):
        for change in ('missing', 'modified', 'extra', 'pair', 'duplicate'):
            with self.subTest(change=change):
                self.setUp()
                if change == 'missing': self.client.rows.pop()
                elif change == 'modified': self.client.rows[0]['revision'] = {'N': '2'}
                elif change == 'extra': self.client.rows.append({'pk': {'S': 'different'}, 'sk': {'S': 'other'}})
                elif change == 'pair': self.client.pair_override = [{}, {}]
                else: self.client.rows[1] = self.client.rows[0]
                with self.assertRaises(reader.VerificationError): self.verify()

    def test_paginated_scan_and_uncertain_or_forged_cursors(self):
        first, second = self.client.rows
        cursor = {k: first[k] for k in ('pk', 'sk')}
        self.client.pages = [{'Items': [first], 'LastEvaluatedKey': cursor, **META},
                             {'Items': [second], **META}]
        self.assertTrue(self.verify())
        for page in ({'Items': [first], 'LastEvaluatedKey': {'pk': {'S': 'bad'}, 'sk': {'S': 'bad'}}, **META},
                     {'Items': [], 'LastEvaluatedKey': cursor, **META},
                     {'Items': [first], 'ResponseMetadata': {'HTTPStatusCode': 200, 'RetryAttempts': 1}}):
            with self.subTest(page=page):
                self.setUp()
                self.client.pages = [page]
                with self.assertRaises(reader.VerificationError): self.verify()


if __name__ == '__main__':
    unittest.main()
