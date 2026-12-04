import base64
from dataclasses import asdict, replace
import hashlib
import io
import json
from pathlib import Path
import sys
import unittest
from urllib.parse import parse_qs, urlsplit
from urllib import error, request, response
from email.message import Message

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets' / 'release'))
import github_attempt_reader as reader
import job_witness
import producer_provenance
import test_producer_witness as producer_tests


WORKFLOW = b'name: trusted\non: push\n'
TOKEN = 'synthetic-token-not-a-secret'


class Response:
    status = 200
    def __init__(self, data):
        self.body = data if type(data) is bytes else json.dumps(data).encode('utf-8')
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def read(self, size): return self.body[:size]


class Transport:
    def __init__(self, expected, *, state='in_progress', count=1, mutate=None):
        self.expected, self.state, self.count, self.mutate = expected, state, count, mutate
        self.requests = []
        self.current_reads = 0
    def open(self, req, timeout):
        parsed = urlsplit(req.full_url)
        self.requests.append((parsed.path, parse_qs(parsed.query)))
        assert parsed.scheme == 'https' and parsed.netloc == 'api.github.com'
        assert req.get_header('Authorization') == 'Bearer ' + TOKEN
        expected = self.expected
        repo = {'id': expected.repository_id, 'full_name': expected.repository}
        prefix = '/repos/' + expected.repository
        path = parsed.path
        if path == '/installation/repositories':
            value = {'total_count': 1, 'repositories': [repo]}
        elif path == prefix:
            value = repo
        elif path == prefix + '/contents/.github/workflows/build.yml':
            value = {'type': 'file', 'path': '.github/workflows/build.yml', 'encoding': 'base64',
                     'size': len(WORKFLOW), 'content': base64.b64encode(WORKFLOW).decode('ascii')}
        elif path == prefix + '/actions/runs/' + str(expected.run_id) + '/attempts/' + str(expected.run_attempt) + '/jobs':
            page = int(parse_qs(parsed.query)['page'][0])
            jobs = []
            for index in range(self.count):
                job_id = expected.job_id if index == 0 else expected.job_id + index
                check_id = expected.check_run_id if index == 0 else expected.check_run_id + index
                jobs.append({'id': job_id, 'run_id': expected.run_id, 'run_attempt': expected.run_attempt,
                             'head_sha': expected.sha, 'check_run_url': 'https://api.github.com/repos/'
                             + expected.repository + '/check-runs/' + str(check_id),
                             'name': expected.job_name if index == 0 else 'other-' + str(index),
                             'status': 'in_progress' if self.state == 'in_progress' else 'completed',
                             'conclusion': None if self.state == 'in_progress' else 'success'})
            value = {'total_count': self.count, 'jobs': jobs[(page - 1) * 100:page * 100]}
        elif path in (prefix + '/actions/runs/' + str(expected.run_id),
                      prefix + '/actions/runs/' + str(expected.run_id) + '/attempts/' + str(expected.run_attempt)):
            if '/attempts/' not in path:
                self.current_reads += 1
            value = {'id': expected.run_id, 'run_attempt': expected.run_attempt,
                     'workflow_id': expected.workflow_id, 'head_sha': expected.sha,
                     'head_branch': expected.ref[len('refs/heads/'):], 'event': expected.event_name,
                     'path': '.github/workflows/build.yml', 'repository': repo, 'head_repository': repo,
                     'status': 'in_progress' if self.state == 'in_progress' else 'completed',
                     'conclusion': None if self.state == 'in_progress' else 'success'}
        else:
            raise AssertionError('Unexpected path')
        if self.mutate:
            value = self.mutate(path, parse_qs(parsed.query), value, self)
        if isinstance(value, Exception):
            raise value
        return Response(value)


class AttemptReaderTests(unittest.TestCase):
    def setUp(self):
        self.expected = job_witness.ExpectedJob('owner/repo', 42, 43,
            'owner/repo/.github/workflows/build.yml@refs/heads/main', 'a' * 40,
            'refs/heads/main', 'b' * 40, 'push', 44, 2, 45, 46, 'build', 'stage')
        self.credential = reader.ReadCredential(TOKEN, 101, 102, 1000)
        self.now = 100
        self.allowed = True
    def make(self, *, expected=None, state='in_progress', count=1, mutate=None, verify=None):
        expected = expected or self.expected
        transport = Transport(expected, state=state, count=count, mutate=mutate)
        instance = reader.GitHubAttemptReader(expected, hashlib.sha256(WORKFLOW).hexdigest(), self.credential,
            state=state, verify_credential=verify or (lambda e, c: self.allowed),
            clock=lambda: self.now, transport=transport)
        return instance, transport

    def test_running_and_completed_readers_integrate_with_witness_callbacks(self):
        for state in ('in_progress', 'completed_success'):
            instance, transport = self.make(state=state)
            observed = instance.lookup(self.expected)
            self.assertEqual(observed.run['run_attempt'], 2)
            self.assertTrue(observed.listing.complete)
            self.assertEqual(instance.state, state)
            self.assertTrue(instance.matches_credential(self.credential))
            self.assertFalse(instance.matches_credential(replace(self.credential)))
            self.assertNotIn(TOKEN, repr(self.credential))
            self.assertFalse(hasattr(instance, 'credential'))
            job_paths = [query for path, query in transport.requests if path.endswith('/jobs')]
            self.assertEqual(job_paths, [{'per_page': ['100'], 'page': ['1']},
                                         {'per_page': ['100'], 'page': ['2']}])
        values = asdict(self.expected); values.pop('environment')
        producer = producer_provenance.ProducerJob(**values)
        instance, _ = self.make(expected=producer)
        self.assertTrue(instance.lookup(producer).listing.complete)

    def test_multi_page_and_terminal_probe(self):
        instance, transport = self.make(count=101)
        self.assertEqual(instance.lookup(self.expected).listing.total_count, 101)
        self.assertEqual(len([1 for path, _ in transport.requests if path.endswith('/jobs')]), 3)
        def extra(path, query, value, _):
            if path.endswith('/jobs') and query.get('page') == ['2']:
                value['jobs'] = [{'id': 999, 'run_id': 44, 'run_attempt': 2}]
            return value
        instance, _ = self.make(count=100, mutate=extra)
        with self.assertRaises(reader.AttemptReadDenied): instance.lookup(self.expected)

    def test_latest_attempt_drift_before_or_after_denies(self):
        for changed_at in (1, 2):
            def mutate(path, query, value, transport):
                if path.endswith('/actions/runs/44') and transport.current_reads == changed_at:
                    value['run_attempt'] = 3
                return value
            instance, _ = self.make(mutate=mutate)
            with self.subTest(changed_at=changed_at), self.assertRaises(reader.AttemptReadDenied):
                instance.lookup(self.expected)

    def test_latest_run_metadata_must_also_match_exact_attempt(self):
        def mutate(path, query, value, transport):
            if path.endswith('/actions/runs/44') and transport.current_reads == 2:
                value['head_sha'] = 'f' * 40
            return value
        instance, _ = self.make(mutate=mutate)
        with self.assertRaises(reader.AttemptReadDenied):
            instance.lookup(self.expected)

    def test_repository_scope_and_identity_denied(self):
        for fault in ('two', 'wrong-name', 'wrong-id'):
            def mutate(path, query, value, _):
                if path == '/installation/repositories':
                    if fault == 'two': value['total_count'] = 2
                    if fault == 'wrong-name': value['repositories'][0]['full_name'] = 'other/repo'
                    if fault == 'wrong-id': value['repositories'][0]['id'] = 43
                return value
            instance, _ = self.make(mutate=mutate)
            with self.subTest(fault=fault), self.assertRaises(reader.AttemptReadDenied):
                instance.lookup(self.expected)

    def test_workflow_substitution_duplicate_json_and_token_redaction(self):
        for fault in ('digest', 'json', 'exception', 'reflected-token'):
            def mutate(path, query, value, _):
                if '/contents/' in path:
                    if fault == 'digest': value['content'] = base64.b64encode(b'changed').decode('ascii')
                    if fault == 'json': return b'{"type":"file","type":"file"}'
                    if fault == 'exception': return ValueError('bad ' + TOKEN)
                    if fault == 'reflected-token': value['unexpected'] = TOKEN
                return value
            instance, _ = self.make(mutate=mutate)
            with self.subTest(fault=fault), self.assertRaises(reader.AttemptReadDenied) as caught:
                instance.lookup(self.expected)
            self.assertNotIn(TOKEN, str(caught.exception))

    def test_expiry_credential_revocation_and_identity_change_denied(self):
        def expire(path, query, value, _):
            if path.endswith('/jobs'): self.now = 1000
            return value
        instance, _ = self.make(mutate=expire)
        with self.assertRaises(reader.AttemptReadDenied): instance.lookup(self.expected)
        self.now = 100
        instance, _ = self.make()
        self.allowed = False
        with self.assertRaises(reader.AttemptReadDenied): instance.lookup(self.expected)
        self.allowed = True
        with self.assertRaises(reader.AttemptReadDenied):
            instance.lookup(replace(self.expected, run_attempt=3))

    def test_secret_bearing_failures_do_not_chain_exceptions(self):
        def secret_failure(*_args):
            raise ValueError('sensitive callback or transport: ' + TOKEN)

        def assert_redacted(action):
            with self.assertRaises(reader.AttemptReadDenied) as caught:
                action()
            self.assertNotIn(TOKEN, str(caught.exception))
            self.assertIsNone(caught.exception.__context__)
            self.assertIsNone(caught.exception.__cause__)

        # The constructor wraps a credential-verifier exception.
        with self.subTest(boundary='constructor'):
            assert_redacted(lambda: self.make(verify=secret_failure))

        # Each method is exercised directly, not only through lookup's wrapper.
        instance, _ = self.make()
        instance._verify_credential = secret_failure
        with self.subTest(boundary='credential'):
            assert_redacted(instance._credential_check)

        def fail_transport(path, query, value, transport):
            return ValueError('sensitive transport: ' + TOKEN)
        instance, _ = self.make(mutate=fail_transport)
        with self.subTest(boundary='transport'):
            assert_redacted(lambda: instance._get('/installation/repositories'))

        class FailedClose(error.HTTPError):
            def close(self):
                # Release the in-memory response before simulating a failing
                # close, so Python does not emit a secret-bearing warning at GC.
                super().close()
                raise ValueError('sensitive close: ' + TOKEN)

        def http_failure(path, query, value, transport):
            return FailedClose('https://api.github.com/', 500, TOKEN, None, None)
        instance, _ = self.make(mutate=http_failure)
        with self.subTest(boundary='http-close'):
            assert_redacted(lambda: instance._get('/installation/repositories'))

        instance, _ = self.make()
        instance._scope = secret_failure
        with self.subTest(boundary='lookup'):
            assert_redacted(lambda: instance.lookup(self.expected))

        def invalid_workflow(path, query, value, transport):
            if '/contents/' in path:
                value['content'] = 'invalid%%%'
            return value
        instance, _ = self.make(mutate=invalid_workflow)
        with self.subTest(boundary='workflow-decode'):
            assert_redacted(instance._workflow)

    def test_incomplete_duplicate_or_wrong_job_denied(self):
        for fault in ('duplicate', 'wrong-check', 'failure', 'count'):
            def mutate(path, query, value, _):
                if path.endswith('/jobs') and query.get('page') == ['1']:
                    if fault == 'duplicate':
                        value['jobs'].append(dict(value['jobs'][0])); value['total_count'] = 2
                    if fault == 'wrong-check': value['jobs'][0]['check_run_url'] += '0'
                    if fault == 'failure': value['jobs'][0]['conclusion'] = 'failure'
                    if fault == 'count': value['total_count'] = 2
                return value
            instance, _ = self.make(mutate=mutate)
            with self.subTest(fault=fault), self.assertRaises(reader.AttemptReadDenied):
                instance.lookup(self.expected)

    def test_redirect_never_forwards_credential(self):
        class RedirectHandler(request.HTTPSHandler):
            def __init__(self): self.urls = []
            def https_open(self, req):
                self.urls.append(req.full_url)
                headers = Message(); headers['Location'] = 'https://attacker.invalid/secret'
                reply = response.addinfourl(io.BytesIO(b''), headers, req.full_url, code=302)
                reply.msg = 'Found'
                return reply
        handler = RedirectHandler()
        opener = request.build_opener(request.ProxyHandler({}), reader._NoRedirect(), handler)
        instance = reader.GitHubAttemptReader(self.expected, hashlib.sha256(WORKFLOW).hexdigest(),
            self.credential, state='in_progress', verify_credential=lambda e, c: True,
            clock=lambda: self.now, transport=opener)
        with self.assertRaises(reader.AttemptReadDenied) as caught:
            instance.lookup(self.expected)
        self.assertEqual(len(handler.urls), 1)
        self.assertTrue(handler.urls[0].startswith('https://api.github.com/'))
        self.assertNotIn(TOKEN, str(caught.exception))


class ProducerReaderIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        producer_tests.ProducerWitnessTests.setUpClass()

    @classmethod
    def tearDownClass(cls):
        producer_tests.ProducerWitnessTests.tearDownClass()

    def test_actual_reader_supplies_real_signed_producer_witness(self):
        fixture = producer_tests.ProducerWitnessTests('test_real_oidc_and_ed25519_producer_witness')
        fixture.setUp()
        credential = reader.ReadCredential(TOKEN, 101, 102, 1000)
        transport = Transport(fixture.expected)
        instance = reader.GitHubAttemptReader(fixture.expected, hashlib.sha256(WORKFLOW).hexdigest(),
            credential, state='in_progress', verify_credential=lambda e, c: True,
            clock=lambda: fixture.now, transport=transport)
        fixture.service.job_lookup = instance.lookup
        challenge, token = fixture.start()
        envelope = fixture.service.sign(fixture.digest, challenge['nonce'], token)
        self.assertIsNone(producer_provenance._verify_witness(fixture.policy, envelope,
                                                              openssl=fixture.openssl))
        self.assertEqual(fixture.observations, 3)
        self.assertEqual(len(fixture.signatures), 1)
        self.assertNotIn(token, repr(envelope))


if __name__ == '__main__':
    unittest.main()
