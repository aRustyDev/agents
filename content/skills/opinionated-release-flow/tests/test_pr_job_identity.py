import copy
from dataclasses import replace
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'assets/release'),
                str(ROOT.parent / 'github-environment-planning/assets/release-protection')]
import job_witness
import oidc_validator
import pr_job_identity as identity
from test_job_witness import b64, compact


class PRJobIdentityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.openssl = '/opt/homebrew/bin/openssl' if Path('/opt/homebrew/bin/openssl').exists() else shutil.which('openssl')
        if not cls.openssl:
            raise unittest.SkipTest('OpenSSL unavailable')
        cls.private = str(Path(cls.tmp.name) / 'oidc.pem')
        subprocess.run([cls.openssl, 'genpkey', '-algorithm', 'RSA', '-pkeyopt', 'rsa_keygen_bits:2048',
                        '-out', cls.private], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        modulus = subprocess.check_output([cls.openssl, 'rsa', '-in', cls.private, '-noout', '-modulus'],
                                          stderr=subprocess.DEVNULL).decode().strip().split('=', 1)[1]
        cls.jwks = compact({'keys': [{'kid': 'test-key', 'kty': 'RSA', 'alg': 'RS256', 'use': 'sig',
                                      'n': b64(bytes.fromhex(modulus)), 'e': b64(b'\x01\x00\x01')}]})

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.now = 100
        self.workflow = b'fixture workflow'
        self.e = identity.ExpectedPRJob(repository='fixture/repo', repository_id=100, pull_request=7,
            base_ref='refs/heads/main', head_ref='refs/heads/candidate', head_sha='a' * 40, merge_sha='b' * 40,
            oidc_base_ref='main', oidc_head_ref='candidate',
            workflow_id=11, workflow_path='.github/workflows/observer.yml',
            workflow_ref='fixture/repo/.github/workflows/observer.yml@refs/pull/7/merge',
            workflow_sha='c' * 40, workflow_sha256=hashlib.sha256(self.workflow).hexdigest(),
            run_id=14, attempt=2, job_id=12, check_run_id=13, job_name='observe',
            binding_digest='sha256:' + 'd' * 64)
        self.nonce = 'f' * 64
        self.aud = identity.audience(self.e.binding_digest, self.nonce)
        self.claims = {'iss': job_witness.ISSUER, 'aud': self.aud, 'iat': 90, 'nbf': 90, 'exp': 110,
            'repository': self.e.repository, 'repository_id': '100', 'workflow_ref': self.e.workflow_ref,
            'workflow_sha': self.e.workflow_sha, 'ref': 'refs/pull/7/merge', 'sha': self.e.merge_sha,
            'base_ref': self.e.oidc_base_ref, 'head_ref': self.e.oidc_head_ref,
            'event_name': 'pull_request', 'run_id': '14', 'run_attempt': '2', 'check_run_id': '13'}
        assoc = {'number': 7, 'base': {'ref': 'main', 'repo': {'id': 100}},
                 'head': {'ref': 'candidate', 'repo': {'id': 100}, 'sha': 'e' * 40}}
        self.run = {'id': 14, 'run_attempt': 2, 'workflow_id': 11, 'head_sha': self.e.head_sha,
            'event': 'pull_request', 'head_branch': 'candidate', 'path': self.e.workflow_path,
            'status': 'in_progress', 'conclusion': None, 'pull_requests': [assoc],
            'repository': {'id': 100, 'full_name': self.e.repository},
            'head_repository': {'id': 100, 'full_name': self.e.repository}}
        self.job = {'id': 12, 'run_id': 14, 'run_attempt': 2, 'head_sha': self.e.head_sha,
            'check_run_url': 'https://api.github.com/repos/fixture/repo/check-runs/13',
            'name': 'observe', 'status': 'in_progress', 'conclusion': None}
        self.lookups, self.graphs = 0, 0

    def token(self, claims=None):
        header = b64(compact({'alg': 'RS256', 'kid': 'test-key', 'typ': 'JWT'}))
        data = (header + '.' + b64(compact(claims or self.claims))).encode('ascii')
        signature = subprocess.check_output([self.openssl, 'dgst', '-sha256', '-sign', self.private],
                                            input=data, stderr=subprocess.DEVNULL)
        return data.decode() + '.' + b64(signature)

    def validator(self, aud):
        return oidc_validator.GitHubOIDCValidator(aud, fetch_jwks=lambda: self.jwks,
                                                 openssl=self.openssl, clock=lambda: self.now)

    def lookup(self, expected):
        self.lookups += 1
        listing = SimpleNamespace(complete=True, run_id=14, attempt=2, total_count=1,
                                  jobs=[copy.deepcopy(self.job)])
        return copy.deepcopy(self.run), copy.deepcopy(self.run), listing

    def graph(self, expected, observation, digest):
        self.graphs += 1
        return expected == self.e and digest == self.e.binding_digest

    def verify(self, token=None, **kwargs):
        params = dict(validator_factory=self.validator, lookup=self.lookup,
                      read_workflow=lambda path, sha: self.workflow,
                      verify_event_graph=self.graph, clock=lambda: self.now)
        params.update(kwargs)
        return identity.verify(token or self.token(), self.e, self.nonce, **params)

    def test_signed_merge_oidc_and_distinct_rest_head_are_checked_twice(self):
        self.assertTrue(self.verify())
        self.assertEqual((self.lookups, self.graphs), (2, 2))
        self.assertNotEqual(self.e.head_sha, self.e.merge_sha)
        # Nested association SHA is intentionally not treated as event-time H.
        self.assertNotEqual(self.run['pull_requests'][0]['head']['sha'], self.e.head_sha)

    def test_bad_claims_signature_attempt_and_audience_are_denied(self):
        for field, value in [('sha', self.e.head_sha), ('ref', self.e.head_ref), ('run_attempt', '1'),
                             ('check_run_id', '99'), ('event_name', 'push'), ('environment', 'release'),
                             ('base_ref', 'other'), ('head_ref', 'other'),
                             ('aud', job_witness.audience(self.e.binding_digest, self.nonce))]:
            claims = dict(self.claims); claims[field] = value
            with self.subTest(field=field), self.assertRaises(identity.PRIdentityDenied):
                self.verify(self.token(claims))
        for field in ('base_ref', 'head_ref'):
            claims = dict(self.claims); del claims[field]
            with self.assertRaises(identity.PRIdentityDenied): self.verify(self.token(claims))
        token = self.token(); bad = token[:-1] + ('A' if token[-1] != 'A' else 'B')
        with self.assertRaises(identity.PRIdentityDenied): self.verify(bad)

    def test_latest_exact_attempt_fork_retarget_and_incomplete_listing_deny(self):
        for mutate in (lambda r: r.update(run_attempt=3), lambda r: r['head_repository'].update(id=101),
                       lambda r: r['pull_requests'][0]['base'].update(ref='other'),
                       lambda r: r.update(head_sha=self.e.merge_sha), lambda r: r.update(pull_requests=[])):
            run = copy.deepcopy(self.run); mutate(run)
            def lookup(_):
                listing = SimpleNamespace(complete=True, run_id=14, attempt=2, total_count=1, jobs=[self.job])
                return run, copy.deepcopy(self.run), listing
            with self.assertRaises(identity.PRIdentityDenied): self.verify(lookup=lookup)
        def incomplete(_):
            listing = SimpleNamespace(complete=False, run_id=14, attempt=2, total_count=1, jobs=[self.job])
            return self.run, self.run, listing
        with self.assertRaises(identity.PRIdentityDenied): self.verify(lookup=incomplete)

    def test_job_mismatch_and_workflow_drift_deny(self):
        for change in ({'id': 99}, {'run_attempt': 1}, {'check_run_url': 'https://api.github.com/repos/fixture/repo/check-runs/99'},
                       {'head_sha': self.e.merge_sha}, {'status': 'completed', 'conclusion': 'success'}):
            self.setUp(); self.job.update(change)
            with self.assertRaises(identity.PRIdentityDenied): self.verify()
        self.setUp()
        with self.assertRaises(identity.PRIdentityDenied): self.verify(read_workflow=lambda *_: b'changed')

    def test_event_graph_is_required_and_bracketed(self):
        with self.assertRaises(identity.PRIdentityDenied): self.verify(verify_event_graph=lambda *_: False)
        calls = []
        def moved(*_):
            calls.append(1)
            return len(calls) == 1
        with self.assertRaises(identity.PRIdentityDenied): self.verify(verify_event_graph=moved)
        self.assertEqual(len(calls), 2)

    def test_expiry_after_slow_reads_and_bad_host_pins_deny(self):
        def slow(*_):
            self.now = 110
            return True
        with self.assertRaises(identity.PRIdentityDenied): self.verify(verify_event_graph=slow)
        self.setUp()
        self.e = replace(self.e, merge_sha=self.e.head_sha)
        with self.assertRaises(identity.PRIdentityDenied): self.verify()

    def test_workflow_ref_is_independently_pinned_not_assumed_from_merge_ref(self):
        self.e = replace(self.e, workflow_ref='fixture/repo/.github/workflows/observer.yml@refs/heads/main')
        self.claims['workflow_ref'] = self.e.workflow_ref
        self.assertTrue(self.verify())

    def test_caller_or_callback_mutation_of_frozen_pins_denies(self):
        def mutate_pinned(expected, *_):
            object.__setattr__(expected, 'head_sha', '9' * 40)
            return True
        with self.assertRaises(identity.PRIdentityDenied): self.verify(verify_event_graph=mutate_pinned)
        self.setUp()
        def mutate_original(*_):
            object.__setattr__(self.e, 'head_sha', '9' * 40)
            return True
        with self.assertRaises(identity.PRIdentityDenied): self.verify(verify_event_graph=mutate_original)


if __name__ == '__main__': unittest.main()
