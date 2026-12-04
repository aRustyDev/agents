import base64
import copy
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import sys
import traceback
import unittest
from urllib.parse import parse_qs, urlsplit

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets' / 'release'))
import github_attempt_reader as shared
import github_pr_observer_reader as reader
import pr_job_identity as identity

TOKEN = 'synthetic-pr-reader-token'
WORKFLOW = b'name: reviewed observer\non: pull_request\n'


class Response:
    status = 200
    def __init__(self, value): self.body = value if type(value) is bytes else json.dumps(value).encode()
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def read(self, n): return self.body[:n]


class Transport:
    def __init__(self, e, count=1, mutate=None):
        self.e, self.count, self.mutate = e, count, mutate
        self.requests, self.latest_reads, self.pr_reads = [], 0, 0
    def open(self, req, timeout):
        parsed = urlsplit(req.full_url)
        assert (parsed.scheme, parsed.netloc, timeout) == ('https', 'api.github.com', 10)
        assert req.get_header('Authorization') == 'Bearer ' + TOKEN
        path, query = parsed.path, parse_qs(parsed.query)
        self.requests.append((path, query))
        e, prefix = self.e, '/repos/' + self.e.repository
        repo = {'id': e.repository_id, 'full_name': e.repository}
        def side(ref): return {'ref': ref[len('refs/heads/'):], 'repo': dict(repo)}
        if path == '/installation/repositories': value = {'total_count': 1, 'repositories': [repo]}
        elif path == prefix: value = repo
        elif path == prefix + '/pulls/' + str(e.pull_request):
            self.pr_reads += 1
            value = {'number': e.pull_request, 'state': 'open', 'merged_at': None,
                     'base': side(e.base_ref), 'head': side(e.head_ref)}
            value['head']['sha'] = e.head_sha
        elif path == prefix + '/contents/' + e.workflow_path:
            assert query == {'ref': [e.workflow_sha]}
            value = {'type': 'file', 'path': e.workflow_path, 'encoding': 'base64',
                     'size': len(WORKFLOW), 'content': base64.b64encode(WORKFLOW).decode()}
        elif path == prefix + '/actions/runs/' + str(e.run_id) + '/attempts/' + str(e.attempt) + '/jobs':
            page = int(query['page'][0]); jobs = []
            for n in range(self.count):
                jobs.append({'id': e.job_id + n, 'run_id': e.run_id, 'run_attempt': e.attempt,
                    'head_sha': e.head_sha, 'check_run_url': 'https://api.github.com/repos/'
                    + e.repository + '/check-runs/' + str(e.check_run_id + n),
                    'name': e.job_name if n == 0 else 'other-' + str(n), 'status': 'in_progress', 'conclusion': None})
            value = {'total_count': self.count, 'jobs': jobs[(page - 1) * 100:page * 100]}
        elif path in (prefix + '/actions/runs/' + str(e.run_id),
                      prefix + '/actions/runs/' + str(e.run_id) + '/attempts/' + str(e.attempt)):
            if '/attempts/' not in path: self.latest_reads += 1
            value = {'id': e.run_id, 'run_attempt': e.attempt, 'workflow_id': e.workflow_id,
                'event': 'pull_request', 'head_sha': e.head_sha, 'head_branch': e.head_ref[len('refs/heads/'):],
                'path': e.workflow_path, 'status': 'in_progress', 'conclusion': None,
                'repository': dict(repo), 'head_repository': dict(repo),
                'pull_requests': [{'number': e.pull_request, 'base': side(e.base_ref), 'head': side(e.head_ref)}]}
            value['pull_requests'][0]['head']['sha'] = 'f' * 40
        else: raise AssertionError('unexpected path')
        if self.mutate: value = self.mutate(path, query, value, self)
        if isinstance(value, Exception): raise value
        return Response(value)


class PRObserverReaderTests(unittest.TestCase):
    def setUp(self):
        self.e = identity.ExpectedPRJob(repository='fixture/repo', repository_id=100, pull_request=7,
            base_ref='refs/heads/main', head_ref='refs/heads/candidate', head_sha='a' * 40, merge_sha='b' * 40,
            oidc_base_ref='main', oidc_head_ref='candidate', workflow_id=11,
            workflow_path='.github/workflows/observer.yml',
            workflow_ref='fixture/repo/.github/workflows/observer.yml@refs/pull/7/merge',
            workflow_sha='c' * 40, workflow_sha256=hashlib.sha256(WORKFLOW).hexdigest(),
            run_id=14, attempt=2, job_id=12, check_run_id=13, job_name='observe',
            binding_digest='sha256:' + 'd' * 64)
        self.credential = shared.ReadCredential(TOKEN, 101, 102, 1000)
        self.now, self.allowed = 100, True

    def make(self, count=1, mutate=None, verify=None):
        transport, seen = Transport(self.e, count, mutate), []
        def check(e, c):
            seen.append((type(e), e, c is self.credential))
            return self.allowed if verify is None else verify(e, c)
        instance = reader.GitHubPRObserverReader(self.e, self.credential, verify_credential=check,
                                                  clock=lambda: self.now, transport=transport)
        return instance, transport, seen

    def test_scoped_pr_pins_and_complete_multipage_observations(self):
        instance, transport, seen = self.make(count=101)
        latest, exact, listing = instance.lookup(self.e)
        self.assertEqual((latest['head_sha'], exact['head_sha']), (self.e.head_sha, self.e.head_sha))
        self.assertEqual(listing.total_count, 101)
        self.assertEqual(instance.read_workflow(self.e.workflow_path, self.e.workflow_sha), WORKFLOW)
        self.assertTrue(all(kind is identity.ExpectedPRJob and value == self.e and same for kind, value, same in seen))
        self.assertTrue(instance.matches_credential(self.credential))
        self.assertNotIn(TOKEN, repr(self.credential))
        self.assertEqual([q['page'] for p, q in transport.requests if p.endswith('/jobs')], [['1'], ['2'], ['3']])
        self.assertNotEqual(latest['pull_requests'][0]['head']['sha'], self.e.head_sha)

    def test_attempt_and_pr_drift_before_or_after_denied(self):
        for kind in ('latest-first', 'latest-second', 'head-first', 'head-second', 'fork', 'retarget', 'closed'):
            def mutate(path, query, value, t):
                if path.endswith('/actions/runs/14') and kind.startswith('latest-'):
                    if t.latest_reads == (1 if kind.endswith('first') else 2): value['run_attempt'] = 3
                if path.endswith('/pulls/7'):
                    if kind.startswith('head-') and t.pr_reads == (1 if kind.endswith('first') else 2): value['head']['sha'] = '9' * 40
                    if kind == 'fork': value['head']['repo']['id'] = 101
                    if kind == 'retarget': value['base']['ref'] = 'other'
                    if kind == 'closed': value['state'] = 'closed'
                return value
            instance, _, _ = self.make(mutate=mutate)
            with self.subTest(kind=kind), self.assertRaises(reader.PRReadDenied): instance.lookup(self.e)

    def test_incomplete_jobs_scope_and_workflow_denied(self):
        for kind in ('duplicate', 'wrong-attempt', 'total', 'extra-page', 'scope', 'path', 'digest', 'size', 'encoding', 'duplicate-json', 'reflected-token'):
            def mutate(path, query, value, t):
                if path == '/installation/repositories' and kind == 'scope': value['total_count'] = 2
                if '/contents/' in path:
                    if kind == 'path': value['path'] = '.github/workflows/other.yml'
                    if kind == 'digest': value['content'] = base64.b64encode(b'other').decode()
                    if kind == 'size': value['size'] = 2 * 1024 * 1024
                    if kind == 'encoding': value['content'] = 'invalid%%'
                    if kind == 'duplicate-json': return b'{"type":"file","type":"file"}'
                    if kind == 'reflected-token': value['unexpected'] = TOKEN
                if path.endswith('/jobs') and query['page'] == ['1']:
                    if kind == 'duplicate': value['jobs'].append(copy.deepcopy(value['jobs'][0])); value['total_count'] = 2
                    if kind == 'wrong-attempt': value['jobs'][0]['run_attempt'] = 1
                    if kind == 'total': value['total_count'] = 2
                if path.endswith('/jobs') and query['page'] == ['2'] and kind == 'extra-page':
                    value['jobs'] = [{'id': 123, 'run_id': 14, 'run_attempt': 2}]
                return value
            instance, _, _ = self.make(mutate=mutate)
            with self.subTest(kind=kind), self.assertRaises(reader.PRReadDenied): instance.lookup(self.e)

    def test_credential_expiry_revocation_and_pin_mutations_denied(self):
        instance, _, _ = self.make(); self.allowed = False
        with self.assertRaises(reader.PRReadDenied): instance.lookup(self.e)
        self.allowed = True; self.now = 1000
        with self.assertRaises(reader.PRReadDenied): instance.lookup(self.e)
        self.now = 100; instance, _, _ = self.make()
        object.__setattr__(self.credential, 'expires_at', 2000)
        with self.assertRaises(reader.PRReadDenied): instance.lookup(self.e)
        object.__setattr__(self.credential, 'expires_at', 1000)
        object.__setattr__(self.e, 'head_sha', '9' * 40)
        with self.assertRaises(reader.PRReadDenied): instance.lookup(self.e)

    def test_credential_expires_or_is_revoked_during_collection(self):
        for cause in ('expiry', 'revocation'):
            self.setUp()
            def mutate(path, query, value, _transport):
                if path.endswith('/jobs'):
                    if cause == 'expiry': self.now = self.credential.expires_at
                    else: self.allowed = False
                return value
            instance, _, _ = self.make(mutate=mutate)
            with self.subTest(cause=cause), self.assertRaises(reader.PRReadDenied):
                instance.lookup(self.e)

    def test_callback_cannot_change_derived_scope_or_transport(self):
        for attribute, value in (('_prefix', '/repos/other/repo'), ('_max_jobs', 255),
                                 ('_metadata', reader._Metadata('other/repo', 100, 14, 2)),
                                 ('_opener', object())):
            box = {}
            def alter(_expected, _credential):
                if 'instance' in box: setattr(box['instance'], attribute, value)
                return True
            instance, transport, _ = self.make(verify=alter)
            box['instance'] = instance
            with self.subTest(attribute=attribute), self.assertRaises(reader.PRReadDenied):
                instance.lookup(self.e)
            self.assertEqual(transport.requests, [])

    def test_boolean_does_not_match_integer_metadata(self):
        self.e = replace(self.e, run_id=1)
        box = {}
        def alter(_expected, _credential):
            if 'instance' in box:
                box['instance']._metadata = reader._Metadata(self.e.repository, self.e.repository_id, True, self.e.attempt)
            return True
        instance, transport, _ = self.make(verify=alter)
        box['instance'] = instance
        with self.assertRaises(reader.PRReadDenied): instance.lookup(self.e)
        self.assertEqual(transport.requests, [])

    def test_path_pins_secret_redaction_and_no_redirect(self):
        instance, _, _ = self.make()
        with self.assertRaises(reader.PRReadDenied): instance.read_workflow('other', self.e.workflow_sha)
        with self.assertRaises(reader.PRReadDenied): instance.read_workflow(self.e.workflow_path, 'f' * 40)
        def secret(path, query, value, t): return ValueError('sensitive ' + TOKEN)
        instance, _, _ = self.make(mutate=secret)
        try: raise ValueError('ambient ' + TOKEN)
        except ValueError:
            with self.assertRaises(reader.PRReadDenied) as caught: instance.lookup(self.e)
        self.assertNotIn(TOKEN, ''.join(traceback.format_exception(type(caught.exception), caught.exception, caught.exception.__traceback__)))
        self.assertIsNone(shared._NoRedirect().redirect_request(None, None, 302, 'redirect', {}, 'https://other.invalid/'))


class PRObserverIdentityIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import test_pr_job_identity as proof
        cls.proof_type = proof.PRJobIdentityTests
        cls.proof_type.setUpClass()

    @classmethod
    def tearDownClass(cls): cls.proof_type.tearDownClass()

    def test_real_reader_composes_with_signed_synthetic_oidc(self):
        p = self.proof_type('test_signed_merge_oidc_and_distinct_rest_head_are_checked_twice')
        p.setUp()
        p.e = replace(p.e, workflow_sha256=hashlib.sha256(WORKFLOW).hexdigest())
        cred = shared.ReadCredential(TOKEN, 101, 102, 1000)
        transport = Transport(p.e)
        instance = reader.GitHubPRObserverReader(p.e, cred, verify_credential=lambda *_: True,
                                                  clock=lambda: p.now, transport=transport)
        self.assertTrue(identity.verify(p.token(), p.e, p.nonce, validator_factory=p.validator,
            lookup=instance.lookup, read_workflow=instance.read_workflow,
            verify_event_graph=p.graph, clock=lambda: p.now))
        self.assertEqual(p.graphs, 2)
        self.assertGreaterEqual(transport.pr_reads, 4)


class PRObserverWitnessIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import test_pr_observer_witness as proof
        cls.proof_type = proof.PRObserverWitnessTests
        cls.proof_type.setUpClass()

    @classmethod
    def tearDownClass(cls): cls.proof_type.tearDownClass()

    def test_reader_to_witness_signed_success_and_pre_sign_denials(self):
        import pr_observer_witness as witness
        for scenario in ('success', 'stale-head', 'stale-attempt', 'wrong-scope'):
            p = self.proof_type('test_signed_pr_job_and_projection_round_trip_with_one_time_challenge')
            p.setUp()
            e = replace(p.f.e, workflow_sha256=hashlib.sha256(WORKFLOW).hexdigest())
            p.f.e = replace(e, binding_digest=witness.projection_digest(e))
            def mutate(path, query, value, _transport):
                if scenario == 'stale-head' and path.endswith('/pulls/7'):
                    value['head']['sha'] = '9' * 40
                if scenario == 'stale-attempt' and path.endswith('/actions/runs/14'):
                    value['run_attempt'] = 3
                if scenario == 'wrong-scope' and path == '/installation/repositories':
                    value['total_count'] = 2
                return value
            cred = shared.ReadCredential(TOKEN, 101, 102, 1000)
            transport = Transport(p.f.e, mutate=mutate)
            pr_reader = reader.GitHubPRObserverReader(p.f.e, cred, verify_credential=lambda *_: True,
                                                        clock=lambda: p.f.now, transport=transport)
            p.service = p.make_service(lookup=pr_reader.lookup, read_workflow=pr_reader.read_workflow)
            challenge, token = p.start()
            with self.subTest(scenario=scenario):
                if scenario == 'success':
                    envelope = p.service.sign(challenge['nonce'], token)
                    self.assertTrue(witness.verify_witness(envelope, p.f.e, p.public,
                                                           key_sha256=p.key, openssl=p.openssl))
                    self.assertEqual(len(p.signed), 1)
                    self.assertNotIn(token, repr(envelope))
                    self.assertGreaterEqual(transport.pr_reads, 12)
                else:
                    with self.assertRaises(witness.PRWitnessDenied):
                        p.service.sign(challenge['nonce'], token)
                    self.assertEqual(p.signed, [])


if __name__ == '__main__': unittest.main()
