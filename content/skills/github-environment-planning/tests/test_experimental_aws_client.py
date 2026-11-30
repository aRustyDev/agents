from dataclasses import asdict, replace
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release-protection'))
import experimental_aws_client as client
import experimental_blob_authority as blob
import experimental_checkpoint as checkpoint
import test_experimental_aws_ingress as ingress_tests


DOMAIN = 'a' * 64
GENESIS = checkpoint.Record(DOMAIN, 0, 'settled', 'b' * 64)
TARGET = checkpoint.Target('callback', 101, 'release', 'approve', 7, 1, 8, 9)
INTENT = checkpoint.Record(DOMAIN, 1, 'intent', GENESIS.digest, 'c' * 32, TARGET)


def wire(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii')


class FakeSigner:
    def __init__(self):
        self.calls = []
    def sign(self, method, url, body):
        self.calls.append((method, url, body))
        return {'Authorization': 'sensitive-test-signature'}


class FakeTransport:
    def __init__(self):
        self.calls = []
        self.result = (200, wire({'reserved': True, 'record': json.loads(blob._encode(INTENT))}))
        self.error = None
    def request(self, method, url, body, headers):
        self.calls.append((method, url, body, headers))
        if self.error:
            raise self.error
        return self.result


class JournalApiClientTests(unittest.TestCase):
    def setUp(self):
        self.signer, self.transport = FakeSigner(), FakeTransport()
        self.config = {'region': 'us-east-1', 'account_id': '123456789012', 'api_id': 'abcdefghij',
                       'stage': 'fixture', 'domain': DOMAIN, 'repository_id': 101,
                       'signer': self.signer, 'transport': self.transport}
        self.api = client.JournalApiClient(**self.config)

    def test_exact_pinned_route_and_server_created_intent(self):
        self.assertEqual(self.api.reserve(GENESIS, TARGET), INTENT)
        method, url, body, headers = self.transport.calls[0]
        self.assertEqual((method, url), ('POST', 'https://abcdefghij.execute-api.us-east-1.amazonaws.com/fixture/v1/intents'))
        self.assertEqual(json.loads(body), {'expected': json.loads(blob._encode(GENESIS)), 'target': asdict(TARGET)})
        self.assertNotIn('operation', json.loads(body))
        self.assertEqual(len(self.signer.calls), 1)
        self.assertEqual(headers['Authorization'], 'sensitive-test-signature')

    def test_fresh_head_alone_cannot_detect_rolled_back_local_state(self):
        # Counterexample: this client does not receive or compare local state.
        # An independent common lock and snapshot comparison are required before
        # reserve/effect; an authentic fresh head alone is not that comparison.
        current_local_snapshot = (b'rolled-back', b'old')
        self.assertNotEqual(checkpoint.snapshot_digest(current_local_snapshot), GENESIS.digest)
        self.transport.result = (200, wire({'record': json.loads(blob._encode(GENESIS))}))
        fresh_head = self.api.head()
        self.transport.result = (200, wire({'reserved': True, 'record': json.loads(blob._encode(INTENT))}))
        self.assertEqual(self.api.reserve(fresh_head, TARGET), INTENT)

    def test_head_requires_pinned_domain_and_repository(self):
        self.transport.result = (200, wire({'record': json.loads(blob._encode(GENESIS))}))
        self.assertEqual(self.api.head(), GENESIS)
        self.assertEqual(self.transport.calls[0][0:2],
                         ('GET', 'https://abcdefghij.execute-api.us-east-1.amazonaws.com/fixture/v1/head'))
        for bad in (replace(GENESIS, domain='d' * 64), replace(INTENT, target=replace(TARGET, repository_id=102))):
            self.transport.result = (200, wire({'record': json.loads(blob._encode(bad))}))
            with self.subTest(record=bad), self.assertRaises(client.ClientError):
                self.api.head()

    def test_invalid_local_context_never_sends_request(self):
        for expected, target in ((replace(GENESIS, phase='intent', operation='c' * 32, target=TARGET), TARGET),
                                 (replace(GENESIS, domain='d' * 64), TARGET),
                                 (GENESIS, replace(TARGET, repository_id=102)),
                                 (GENESIS, replace(TARGET, attempt=None))):
            with self.subTest(expected=expected, target=target), self.assertRaises(client.ClientError):
                self.api.reserve(expected, target)
        self.assertEqual(self.signer.calls, [])
        self.assertEqual(self.transport.calls, [])

    def test_response_must_bind_every_intent_field(self):
        bad_records = (replace(INTENT, target=replace(TARGET, run_id=99)),
                       replace(INTENT, target=replace(TARGET, attempt=2)),
                       replace(INTENT, target=replace(TARGET, deployment_id=99)),
                       replace(INTENT, target=replace(TARGET, protected_job_id=99)),
                       replace(INTENT, target=replace(TARGET, action='reject')),
                       replace(INTENT, domain='d' * 64), replace(INTENT, digest='e' * 64),
                       replace(INTENT, generation=3), GENESIS)
        for bad in bad_records:
            self.transport.result = (200, wire({'reserved': True, 'record': json.loads(blob._encode(bad))}))
            with self.subTest(record=bad), self.assertRaises(client.ClientError):
                self.api.reserve(GENESIS, TARGET)

    def test_false_missing_or_forged_success_never_returns_intent(self):
        record = json.loads(blob._encode(INTENT))
        cases = ((200, wire({'reserved': False})), (200, wire({'reserved': 1, 'record': record})),
                 (200, wire({'reserved': True})), (200, b'{"reserved":true,"reserved":true}'),
                 (200, b'{ "reserved": true }'), (201, wire({'reserved': True, 'record': record})),
                 (302, wire({'reserved': True, 'record': record})), (200, b'x' * (1024 * 1024 + 1)))
        for status, body in cases:
            self.transport.result = (status, body)
            with self.subTest(status=status, size=len(body)), self.assertRaises(client.ClientError):
                self.api.reserve(GENESIS, TARGET)

    def test_timeout_or_signer_error_is_sanitized_and_never_retried(self):
        self.transport.error = OSError('sensitive-test-signature')
        with self.assertRaises(client.ClientError) as error:
            self.api.reserve(GENESIS, TARGET)
        self.assertNotIn('sensitive', str(error.exception))
        self.assertEqual(len(self.transport.calls), 1)
        def fail(*args):
            raise RuntimeError('sensitive-token')
        self.signer.sign = fail
        self.transport.calls.clear()
        with self.assertRaises(client.ClientError) as error:
            self.api.reserve(GENESIS, TARGET)
        self.assertNotIn('sensitive', str(error.exception))
        self.assertEqual(self.transport.calls, [])

    def test_rejects_untrusted_endpoint_configuration(self):
        cases = ({'api_id': 'abc.example.com'}, {'region': 'us-east-1.attacker'},
                 {'account_id': '123'}, {'stage': '../other'}, {'domain': 'no'},
                 {'repository_id': True}, {'signer': object()}, {'transport': object()})
        for change in cases:
            with self.subTest(change=change), self.assertRaises(client.ClientError):
                client.JournalApiClient(**{**self.config, **change})
        class Credentials:
            def get_frozen_credentials(self):
                return object()
        signer = client.SigV4Signer(Credentials(), 'us-west-2')
        with self.assertRaises(client.ClientError):
            client.JournalApiClient(**{**self.config, 'signer': signer})

    def test_simulated_client_to_gateway_reserves_exact_target(self):
        fixture = ingress_tests.IngressTests()
        fixture.setUp()
        class SimulatedGateway:
            def request(self, method, url, body, headers):
                # This does not emulate SigV4 authentication or AWS policies.
                self.calls = getattr(self, 'calls', 0) + 1
                assert method == 'POST' and url.endswith('/fixture/v1/intents')
                result = fixture.gateway.handle(ingress_tests.event('/v1/intents', 'POST', body=body.decode('ascii')))
                return result['statusCode'], result['body'].encode('ascii')
        gateway = SimulatedGateway()
        api = client.JournalApiClient(**{**self.config, 'transport': gateway})
        result = api.reserve(GENESIS, TARGET)
        self.assertEqual((result.target, result.generation), (TARGET, 1))
        self.assertEqual(fixture.authority.read(), result)
        with self.assertRaises(client.ClientError):
            api.reserve(GENESIS, TARGET)
        self.assertEqual(gateway.calls, 2)


if __name__ == '__main__':
    unittest.main()
