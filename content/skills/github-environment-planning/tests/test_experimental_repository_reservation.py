from pathlib import Path
import json
import sys
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release-protection'))
import experimental_dynamodb_journal as dynamo
import experimental_aws_ingress as ingress
import experimental_repository_reservation as reservation
from test_experimental_dynamodb_journal import FakeClient, ARN, TABLE_ID

ROLE = 'AROAABCDEFGHIJKLMNOP'
OTHER = 'AROAQRSTUVWXYZABCDEF'
ORIGIN = 'https://api.github.com'
INCARNATION = 'b' * 64


class ReservationTests(unittest.TestCase):
    def setUp(self):
        self.client = FakeClient()
        self.journal = dynamo.DynamoJournal(self.client, table_arn=ARN, table_id=TABLE_ID,
            region='us-east-1', incarnation=INCARNATION, domain=reservation.domain_for_origin(ORIGIN), repository_id=101)
        self.client.partition = self.journal._partition
        self.client.entries = [reservation.genesis_entry(ORIGIN, 101, INCARNATION)]
        self.principal = reservation.Principal(ROLE)
        self.service = self.new_service()

    def new_service(self):
        return reservation.ReservationService(self.journal, origin=ORIGIN, allowed_origins=frozenset({ORIGIN}),
            repository_id=101, incarnation=INCARNATION, readers=frozenset({ROLE, OTHER}), reservers=frozenset({ROLE}))

    def test_reservation_restart_conflict_and_replay(self):
        request = reservation.ReserveRequest('request_1234567890', 1)
        first = self.service.reserve(self.principal, request)
        self.assertTrue(first['reserved'])
        restarted = self.new_service()
        self.assertEqual(restarted.status(self.principal)['revision'], 2)
        self.assertEqual(restarted.reserve(self.principal, request), first)
        self.assertFalse(restarted.reserve(self.principal, reservation.ReserveRequest('different_12345678', 1))['reserved'])
        self.assertFalse(restarted.reserve(self.principal, reservation.ReserveRequest(request.request_id, 2))['reserved'])
        self.assertEqual(self.client.write_calls, 1)

    def test_lost_response_readback_and_replay(self):
        self.client.fail_after = True
        request = reservation.ReserveRequest('request_1234567890', 1)
        with self.assertRaises(dynamo.JournalError):
            self.service.reserve(self.principal, request)
        self.client.fail_after = False
        self.assertTrue(self.new_service().reserve(self.principal, request)['reserved'])
        self.assertEqual(self.client.write_calls, 1)

    def test_two_processes_one_winner(self):
        barrier = threading.Barrier(2, timeout=5)
        outcomes = []

        class ContendingService(reservation.ReservationService):
            def _append_event(self, *args):
                barrier.wait()
                return super()._append_event(*args)

        config = dict(origin=ORIGIN, allowed_origins=frozenset({ORIGIN}),
                      repository_id=101, incarnation=INCARNATION,
                      readers=frozenset({ROLE, OTHER}), reservers=frozenset({ROLE}))

        def run(n):
            try:
                reply = ContendingService(self.journal, **config).reserve(
                    self.principal, reservation.ReserveRequest(f'request_{n:010}', 1))
                outcomes.append((n, reply['reserved']))
            except dynamo.JournalError:
                outcomes.append((n, None))

        threads = [threading.Thread(target=run, args=(n,)) for n in range(2)]
        for t in threads: t.start()
        for t in threads: t.join()
        self.assertCountEqual([result for _, result in outcomes], [True, None])
        self.assertEqual(self.client.revision, 2)
        loser = next(n for n, result in outcomes if result is None)
        reply = self.new_service().reserve(self.principal, reservation.ReserveRequest(f'request_{loser:010}', 1))
        self.assertFalse(reply['reserved'])

    def test_origin_aliases_cannot_select_a_second_partition(self):
        for alias in ('HTTPS://api.github.com', 'https://api.github.com?',
                      'https://api.github.com#', 'https://a\tpi.github.com',
                      'https://API.github.com', 'https://api.github.com:443'):
            with self.subTest(alias=alias), self.assertRaises(reservation.ReservationError):
                reservation.domain_for_origin(alias)

    def test_authorization_and_genesis_pin(self):
        with self.assertRaises(reservation.ReservationError):
            self.service.reserve(reservation.Principal(OTHER), reservation.ReserveRequest('request_1234567890', 1))
        with self.assertRaises(reservation.ReservationError):
            self.service.status(reservation.Principal('unrecognized'))
        self.client.entries[0] = reservation.genesis_entry(ORIGIN, 102, INCARNATION)
        with self.assertRaises(reservation.ReservationError): self.service.status(self.principal)

    def test_gateway_iam_and_default_deny(self):
        config = ingress.IngressConfig('abcdefghij', '123456789012', 'fixture', frozenset({ROLE, OTHER}))
        gateway = reservation.ReservationIngress(config, self.service)
        path = '/v1/reservations'
        event = {'httpMethod': 'POST', 'path': path, 'resource': path, 'isBase64Encoded': False,
                 'body': json.dumps({'request_id': 'request_1234567890', 'expected_revision': 1}, sort_keys=True, separators=(',', ':')),
                 'requestContext': {'resourcePath': path, 'httpMethod': 'POST', 'path': '/fixture' + path,
                    'apiId': 'abcdefghij', 'stage': 'fixture', 'accountId': '123456789012',
                    'identity': {'accountId': '123456789012', 'caller': ROLE + ':session',
                                 'userArn': 'arn:aws:sts::123456789012:assumed-role/test/session'}}}
        self.assertEqual(gateway.handle(event)['statusCode'], 200)
        event['requestContext']['identity']['caller'] = OTHER + ':session'
        self.assertEqual(gateway.handle(event)['statusCode'], 503)
        event['requestContext']['identity']['caller'] = 'invalid'
        self.assertEqual(gateway.handle(event)['statusCode'], 503)
        self.assertEqual(reservation.lambda_handler(event, None)['statusCode'], 503)


if __name__ == '__main__': unittest.main()
