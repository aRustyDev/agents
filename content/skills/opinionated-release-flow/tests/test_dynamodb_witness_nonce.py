"""Synthetic transaction/gate tests; no AWS service or custody qualification."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import threading
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release'))
import dynamodb_witness_nonce as nonce_store

TABLE = 'arn:aws:dynamodb:us-east-1:123456789012:table/nonce-fixture'
TABLE_ID = 'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee'
META = {'HTTPStatusCode': 200, 'RetryAttempts': 0}


class Gate:
    """Cooperating in-memory model, not a durable or independent gate."""
    def __init__(self):
        self.lock, self.pending = threading.Lock(), {}
        self.fail_finish = False

    def begin(self, key, intent):
        with self.lock:
            if key in self.pending:
                raise RuntimeError('unresolved intent')
            parsed = json.loads(intent)
            assert parsed['binding'] == key and parsed['table_id'] == TABLE_ID
            ticket = (key + ':' + hashlib.sha256(intent).hexdigest()).encode('ascii')
            self.pending[key] = (ticket, intent)
            return ticket

    def finish(self, ticket, request_digest):
        with self.lock:
            key = ticket.decode('ascii').split(':', 1)[0]
            record = self.pending.get(key)
            if self.fail_finish or record is None or record[0] != ticket or hashlib.sha256(record[1]).hexdigest() != request_digest:
                raise RuntimeError('finish uncertain')
            del self.pending[key]
            return True

    def check_clear(self, key):
        with self.lock:
            return key not in self.pending


class Client:
    """A minimal independent atomic item model; never contacts AWS."""
    def __init__(self):
        self.lock, self.items = threading.Lock(), {}
        self.ttl, self.table_id = 'DISABLED', TABLE_ID
        self.raise_after_commit, self.calls = False, 0
        self.defer, self.deferred = False, None

    def describe_table(self, **kwargs):
        assert kwargs == {'TableName': TABLE}
        return {'ResponseMetadata': dict(META), 'Table': {'TableArn': TABLE, 'TableId': self.table_id,
            'TableStatus': 'ACTIVE', 'KeySchema': [{'AttributeName': 'pk', 'KeyType': 'HASH'},
                                                    {'AttributeName': 'sk', 'KeyType': 'RANGE'}],
            'AttributeDefinitions': [{'AttributeName': 'pk', 'AttributeType': 'S'},
                                     {'AttributeName': 'sk', 'AttributeType': 'S'}]}}

    def describe_time_to_live(self, **kwargs):
        assert kwargs == {'TableName': TABLE}
        return {'ResponseMetadata': dict(META), 'TimeToLiveDescription': {'TimeToLiveStatus': self.ttl}}

    @staticmethod
    def key(item):
        return item['pk']['S'], item['sk']['S']

    def transact_write_items(self, *, ClientRequestToken, TransactItems):
        assert len(ClientRequestToken) == 36 and len(TransactItems) == 2
        with self.lock:
            self.calls += 1
            if self.defer:
                self.deferred = {'ClientRequestToken': ClientRequestToken, 'TransactItems': copy.deepcopy(TransactItems)}
                raise TimeoutError('request still in flight')
            if 'Put' in TransactItems[0]:
                a, b = (action['Put'] for action in TransactItems)
                assert all(x['TableName'] == TABLE and x['ConditionExpression'] == 'attribute_not_exists(#pk) AND attribute_not_exists(#sk)' for x in (a, b))
                ka, kb = self.key(a['Item']), self.key(b['Item'])
                if ka in self.items or kb in self.items:
                    raise RuntimeError('condition rejected')
                self.items[ka], self.items[kb] = copy.deepcopy(a['Item']), copy.deepcopy(b['Item'])
            else:
                update, check = TransactItems[0]['Update'], TransactItems[1]['ConditionCheck']
                assert update['TableName'] == check['TableName'] == TABLE
                assert update['ConditionExpression'] == '#binding = :binding AND #nonce = :nonce AND #status = :reserved AND #expires > :now'
                assert check['ConditionExpression'] == '#binding = :binding'
                row, marker = self.items.get(self.key(update['Key'])), self.items.get(self.key(check['Key']))
                v = update['ExpressionAttributeValues']
                if (not row or not marker or row['binding'] != v[':binding'] or row['nonce'] != v[':nonce']
                        or row['status'] != v[':reserved'] or int(row['expires']['N']) <= int(v[':now']['N'])
                        or marker['binding'] != check['ExpressionAttributeValues'][':binding']):
                    raise RuntimeError('condition rejected')
                row['status'] = copy.deepcopy(v[':consumed'])
            if self.raise_after_commit:
                raise TimeoutError('commit response lost')
            return {'ResponseMetadata': dict(META)}

    def transact_get_items(self, *, TransactItems):
        with self.lock:
            responses = []
            for item in TransactItems:
                get = item['Get']
                assert get['TableName'] == TABLE
                value = self.items.get(self.key(get['Key']))
                responses.append({'Item': copy.deepcopy(value)} if value is not None else {})
            return {'ResponseMetadata': dict(META), 'Responses': responses}


class DynamoWitnessNonceTests(unittest.TestCase):
    def setUp(self):
        self.client, self.gate = Client(), Gate()
        self.store = self.new_store()
        self.nonce, self.binding = 'a' * 64, b'purpose/repository/job/attempt'

    def new_store(self):
        return nonce_store.DynamoWitnessNonceStore(self.client, self.gate, table_arn=TABLE,
            table_id=TABLE_ID, region='us-east-1', incarnation='b' * 64, domain='c' * 64)

    def test_one_binding_nonce_and_permanent_consumption(self):
        self.assertTrue(self.store.reserve(self.nonce, self.binding, 100))
        self.assertTrue(self.store.consume(self.nonce, self.binding, 50))
        self.assertTrue(self.store.check_consumed(self.nonce, self.binding, 99))
        with self.assertRaises(nonce_store.NonceStoreError): self.store.check_consumed(self.nonce, self.binding, 100)
        with self.assertRaises(nonce_store.NonceStoreError): self.store.consume(self.nonce, self.binding, 51)
        self.assertEqual(len(self.client.items), 2)

    def test_binding_and_nonce_cannot_be_reserved_twice(self):
        self.assertTrue(self.store.reserve(self.nonce, self.binding, 100))
        with self.assertRaises(nonce_store.NonceStoreError): self.store.reserve('d' * 64, self.binding, 100)
        # Separate synthetic gate models independent reconciliation; the
        # DynamoDB nonce tombstone still blocks a different binding.
        self.store = nonce_store.DynamoWitnessNonceStore(self.client, Gate(), table_arn=TABLE,
            table_id=TABLE_ID, region='us-east-1', incarnation='b' * 64, domain='c' * 64)
        with self.assertRaises(nonce_store.NonceStoreError): self.store.reserve(self.nonce, b'different binding', 100)
        self.assertEqual(len(self.client.items), 2)

    def test_lost_response_after_commit_quarantines_across_restart(self):
        self.client.raise_after_commit = True
        with self.assertRaises(nonce_store.NonceStoreError): self.store.reserve(self.nonce, self.binding, 100)
        self.assertEqual(len(self.client.items), 2)
        intent = json.loads(next(iter(self.gate.pending.values()))[1])
        self.assertEqual(intent['operation'], 'reserve')
        self.assertEqual(len(intent['request']['ClientRequestToken']), 36)
        self.assertEqual(len(intent['request']['TransactItems']), 2)
        self.client.raise_after_commit = False
        restarted = self.new_store()
        with self.assertRaises(nonce_store.NonceStoreError): restarted.reserve('d' * 64, self.binding, 100)
        with self.assertRaises(nonce_store.NonceStoreError): restarted.check_consumed(self.nonce, self.binding, 50)
        self.assertEqual(self.client.calls, 1)

    def test_concurrent_binding_reservations_allow_at_most_one(self):
        barrier, results = threading.Barrier(3), []
        def reserve(value):
            barrier.wait()
            try: results.append(self.store.reserve(value, self.binding, 100))
            except nonce_store.NonceStoreError: results.append(False)
        threads = [threading.Thread(target=reserve, args=(value,)) for value in ('a' * 64, 'd' * 64)]
        for thread in threads: thread.start()
        barrier.wait()
        for thread in threads: thread.join()
        self.assertCountEqual(results, [True, False])
        self.assertEqual(len(self.client.items), 2)

    def test_delayed_old_request_cannot_reopen_binding_after_restart(self):
        self.client.defer = True
        with self.assertRaises(nonce_store.NonceStoreError): self.store.reserve(self.nonce, self.binding, 100)
        intent = json.loads(next(iter(self.gate.pending.values()))[1])
        self.assertEqual(intent['request'], self.client.deferred)
        self.assertEqual(self.client.items, {})
        self.client.defer = False
        restarted = self.new_store()
        with self.assertRaises(nonce_store.NonceStoreError): restarted.reserve('d' * 64, self.binding, 100)
        # Model a previously issued request arriving after the caller restarted;
        # an independent recovery authority must still settle its quarantine.
        self.client.transact_write_items(**self.client.deferred)
        with self.assertRaises(nonce_store.NonceStoreError): restarted.check_consumed(self.nonce, self.binding, 50)
        with self.assertRaises(nonce_store.NonceStoreError): restarted.consume(self.nonce, self.binding, 50)
        self.assertEqual(len(self.client.items), 2)

    def test_expired_token_never_consumes(self):
        self.assertTrue(self.store.reserve(self.nonce, self.binding, 100))
        with self.assertRaises(nonce_store.NonceStoreError): self.store.consume(self.nonce, self.binding, 100)
        row = next(value for value in self.client.items.values() if value['sk'] == {'S': 'state'})
        self.assertEqual(row['status'], {'S': 'reserved'})

    def test_oversized_expiry_fails_closed(self):
        self.assertTrue(self.store.reserve(self.nonce, self.binding, 100))
        self.assertTrue(self.store.consume(self.nonce, self.binding, 50))
        row = next(value for value in self.client.items.values() if value['sk'] == {'S': 'state'})
        row['expires'] = {'N': '9' * 400_000}
        with self.assertRaises(nonce_store.NonceStoreError):
            self.store.check_consumed(self.nonce, self.binding, 50)

    def test_wrong_table_or_enabled_ttl_fails_before_write(self):
        self.client.ttl = 'ENABLED'
        with self.assertRaises(nonce_store.NonceStoreError): self.store.reserve(self.nonce, self.binding, 100)
        self.client.ttl = 'DISABLED'
        self.client.table_id = 'ffffffff-bbbb-cccc-dddd-eeeeeeeeeeee'
        with self.assertRaises(nonce_store.NonceStoreError): self.store.reserve(self.nonce, self.binding, 100)
        self.assertEqual(self.client.calls, 0)

    def test_finish_failure_is_quarantined_and_no_secret_in_error(self):
        self.gate.fail_finish = True
        with self.assertRaises(nonce_store.NonceStoreError) as caught:
            self.store.reserve(self.nonce, self.binding, 100)
        self.assertNotIn(self.binding.decode(), str(caught.exception))
        with self.assertRaises(nonce_store.NonceStoreError): self.new_store().reserve('d' * 64, self.binding, 100)
        self.assertEqual(self.client.calls, 1)

    def test_synthetic_pr_witness_signs_once_and_rejects_restart_replay(self):
        # Real JWT and Ed25519 verification, with a synthetic DynamoDB client
        # and gate. This does not qualify the external authorities.
        import test_pr_observer_witness as fixture
        fixture.PRObserverWitnessTests.setUpClass()
        try:
            f = fixture.PRObserverWitnessTests('test_signed_pr_job_and_projection_round_trip_with_one_time_challenge')
            f.setUp()
            f.service = f.make_service(nonce_store=self.store)
            challenge, token = f.start()
            envelope = f.service.sign(challenge['nonce'], token)
            self.assertTrue(fixture.witness.verify_witness(envelope, f.f.e, f.public,
                            key_sha256=f.key, openssl=f.openssl))
            self.assertEqual(len(f.signed), 1)
            restarted = f.make_service(nonce_store=self.new_store())
            with self.assertRaises(fixture.witness.PRWitnessDenied):
                restarted.sign(challenge['nonce'], token)
            with self.assertRaises(fixture.witness.PRWitnessDenied):
                restarted.challenge()
            self.assertEqual(len(f.signed), 1)
        finally:
            fixture.PRObserverWitnessTests.tearDownClass()


if __name__ == '__main__':
    unittest.main()
