from pathlib import Path
import copy
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release-protection'))
import fixture_dynamo_witness as provider
import fixture_witnessed_journal as witness
import test_fixture_witnessed_journal as fixtures

ARN = 'arn:aws:dynamodb:us-east-1:123456789012:table/separate-witness'
ID = '01234567-89ab-cdef-0123-456789abcdef'
PINS = witness.Pins('scope', 'incarnation', 'arn:aws:dynamodb:us-east-1:123456789012:table/journal#journal-id', f'{ARN}#{ID}')


class Client:
    def __init__(self):
        self.item = None
        self.calls = []
        self.lose = False
        self.table = {'TableArn': ARN, 'TableId': ID, 'TableStatus': 'ACTIVE',
            'KeySchema': [{'AttributeName': 'pk', 'KeyType': 'HASH'}, {'AttributeName': 'sk', 'KeyType': 'RANGE'}],
            'AttributeDefinitions': [{'AttributeName': 'pk', 'AttributeType': 'S'}, {'AttributeName': 'sk', 'AttributeType': 'S'}]}

    def describe_table(self, **args):
        return {'Table': self.table}

    def get_item(self, **args):
        self.calls.append(('get', args))
        return {'Item': copy.deepcopy(self.item)} if self.item is not None else {}

    def update_item(self, **args):
        self.calls.append(('update', args))
        if self.item is None or self.item['state'] != args['ExpressionAttributeValues'][':expected']:
            raise ValueError('conditional failure')
        self.item['state'] = args['ExpressionAttributeValues'][':replacement']
        if self.lose:
            raise TimeoutError('response lost')
        return {'ResponseMetadata': {'HTTPStatusCode': 200, 'RetryAttempts': 0}}


class TestDynamoWitness(unittest.TestCase):
    def setUp(self):
        self.client = Client()
        self.provider = provider.DynamoWitness(self.client, table_arn=ARN, table_id=ID, region='us-east-1', pins=PINS)
        self.sealed = witness.WitnessState(PINS, 'sealed', 1, witness.history_digest((b'genesis',)))
        self.pending = witness.WitnessState(PINS, 'pending', 1, self.sealed.history_digest, 2, 'a' * 64)
        self.client.item = {**self.provider._key, 'state': {'S': provider._encode(self.sealed, PINS)}}

    def test_exact_cas_and_strong_read(self):
        self.assertEqual(self.provider.read(PINS), self.sealed)
        self.assertTrue(self.client.calls[-1][1]['ConsistentRead'])
        self.assertTrue(self.provider.compare_and_swap(PINS, self.sealed, self.pending))
        final = witness.WitnessState(PINS, 'sealed', 2, 'b' * 64)
        self.assertTrue(self.provider.compare_and_swap(PINS, self.pending, final))
        self.assertEqual(self.provider.read(PINS), final)
        with self.assertRaises(provider.DynamoWitnessError):
            self.provider.compare_and_swap(PINS, self.sealed, self.pending)

    def test_transition_and_identity_denial(self):
        invalid = (self.sealed, witness.WitnessState(PINS, 'sealed', 2, 'b' * 64),
                   witness.WitnessState(PINS, 'pending', 1, 'b' * 64, 2, 'a' * 64),
                   witness.WitnessState(PINS, 'pending', 1, self.sealed.history_digest, 3, 'a' * 64))
        for replacement in invalid:
            with self.assertRaises(provider.DynamoWitnessError):
                self.provider.compare_and_swap(PINS, self.sealed, replacement)
        self.client.item = None
        with self.assertRaises(provider.DynamoWitnessError):
            self.provider.read(PINS)
        self.client.table['TableId'] = 'changed'
        with self.assertRaises(provider.DynamoWitnessError):
            self.provider.read(PINS)

    def test_lost_reservation_response_is_pending_after_restart(self):
        self.client.lose = True
        with self.assertRaises(provider.DynamoWitnessError):
            self.provider.compare_and_swap(PINS, self.sealed, self.pending)
        self.client.lose = False
        journal = fixtures.Journal()
        reopened = provider.DynamoWitness(self.client, table_arn=ARN, table_id=ID, region='us-east-1', pins=PINS)
        with self.assertRaises(witness.WitnessError):
            witness.WitnessedJournal(journal, reopened, PINS).read()
        self.assertEqual(len([c for c in self.client.calls if c[0] == 'update']), 1)

    def test_same_physical_table_is_rejected(self):
        pins = witness.Pins('scope', 'incarnation', f'{ARN}#another-id', f'{ARN}#{ID}')
        with self.assertRaises(provider.DynamoWitnessError):
            provider.DynamoWitness(self.client, table_arn=ARN, table_id=ID, region='us-east-1', pins=pins)


if __name__ == '__main__':
    unittest.main()
