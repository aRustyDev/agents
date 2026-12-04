"""Synthetic transports and authority; no event-link custody is established."""
import base64
from dataclasses import replace
import hashlib
import traceback
from pathlib import Path
import sys
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlsplit

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release'))
import github_attempt_reader as reader
import github_candidate_association as candidate
import producer_provenance as producer
import test_producer_provenance as fixtures
from test_github_attempt_reader import Transport, Response, WORKFLOW


class CandidateTransport(Transport):
    def __init__(self, job, association, *, mutate=None, count=1):
        super().__init__(job, state='completed_success')
        self.c, self.mutation, self.count, self.observer_reads, self.pr_reads = association, mutate, count, 0, 0

    def open(self, req, timeout):
        parsed = urlsplit(req.full_url)
        path, query = parsed.path, parse_qs(parsed.query)
        c, repo_name = self.c, self.expected.repository
        prefix = '/repos/' + repo_name
        repo = {'id': c.repository_id, 'full_name': repo_name}
        observer = prefix + '/actions/runs/' + str(c.observer_run_id)
        if path == prefix + '/pulls/' + str(c.pull_request):
            self.pr_reads += 1
            value = {'number': c.pull_request, 'state': 'open', 'merged_at': None,
                     'base': {'ref': c.base_ref[11:], 'repo': repo},
                     'head': {'ref': c.head_ref[11:], 'repo': repo, 'sha': c.final_head_sha}}
        elif path == prefix + '/contents/' + c.observer_workflow:
            value = {'type': 'file', 'path': c.observer_workflow, 'encoding': 'base64',
                     'size': len(WORKFLOW), 'content': base64.b64encode(WORKFLOW).decode('ascii')}
        elif path == observer + '/attempts/' + str(c.observer_attempt) + '/jobs':
            page = int(query['page'][0]); jobs = []
            for i in range(self.count):
                jobs.append({'id': c.observer_job_id + i, 'run_id': c.observer_run_id,
                    'run_attempt': c.observer_attempt, 'head_sha': c.final_head_sha,
                    'name': c.observer_job_name if i == 0 else 'other', 'status': 'completed',
                    'conclusion': 'success', 'check_run_url': 'https://api.github.com' + prefix + '/check-runs/' + str(c.observer_check_run_id + i)})
            value = {'total_count': self.count, 'jobs': jobs[(page-1)*100:page*100]}
        elif path in (observer, observer + '/attempts/' + str(c.observer_attempt)):
            self.observer_reads += 1
            association = {'number': c.pull_request, 'url': 'https://api.github.com' + prefix + '/pulls/' + str(c.pull_request),
                           'base': {'ref': c.base_ref[11:], 'repo': {'id': c.repository_id}},
                           'head': {'ref': c.head_ref[11:], 'repo': {'id': c.repository_id}, 'sha': 'f'*40}}
            value = {'id': c.observer_run_id, 'run_attempt': c.observer_attempt,
                     'workflow_id': c.observer_workflow_id, 'path': c.observer_workflow,
                     'event': c.observer_event, 'head_sha': c.final_head_sha, 'head_branch': c.head_ref[11:],
                     'status': 'completed', 'conclusion': 'success', 'repository': repo,
                     'head_repository': repo, 'pull_requests': [association]}
        else:
            return super().open(req, timeout)
        self.requests.append((path, query))
        assert parsed.scheme == 'https' and parsed.netloc == 'api.github.com'
        if self.mutation:
            value = self.mutation(path, query, value, self)
        if isinstance(value, Exception):
            raise value
        return Response(value)


class CandidateAssociationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): fixtures.ProducerProvenanceTests.setUpClass()
    @classmethod
    def tearDownClass(cls): fixtures.ProducerProvenanceTests.tearDownClass()

    def setUp(self):
        self.f = fixtures.ProducerProvenanceTests('test_real_signature_exact_attempt_and_bounded_artifact_call')
        self.f.setUp()
        self.job = replace(self.f.expected, event_name='workflow_run')
        self.c = producer.CandidateAssociation(100, 23, 100, 100, 'refs/heads/main',
            'refs/heads/release/v1.2.3', 'a'*40, 101, '.github/workflows/observer.yml', '4'*40,
            hashlib.sha256(WORKFLOW).hexdigest(), 'pull_request', 'observe', 102, 2, 103, 104,
            'sha256:' + '8' * 64, 'sha256:' + '9' * 64)
        self.policy = replace(self.f.policy, expected_job=self.job, candidate=self.c)

    def make(self, *, mutate=None, count=1, authority=lambda *_: True):
        transport = CandidateTransport(self.job, self.c, mutate=mutate, count=count)
        client = reader.GitHubAttemptReader(self.job, hashlib.sha256(WORKFLOW).hexdigest(), self.f.credential,
            state='completed_success', verify_credential=lambda *_: True, clock=lambda: 100, transport=transport)
        verify = candidate.GitHubCandidateAssociation(self.policy, client, verify_event_link=authority)
        return verify, client.lookup(self.job), transport

    def test_exact_reads_and_multi_page_with_separate_authority(self):
        calls = []
        def authority(*args): calls.append(args); return True
        verify, observed, transport = self.make(count=101, authority=authority)
        self.assertTrue(verify(self.policy, observed, producer.evidence_digest(self.policy)))
        self.assertEqual(len(calls), 1)
        self.assertEqual(len([x for x in transport.requests if '/runs/102/attempts/2/jobs' in x[0]]), 6)
        self.assertNotIn(self.f.credential.token, repr(calls))

    def test_missing_authority_and_wrong_binding_denied(self):
        verify, observed, _ = self.make(authority=lambda *_: False)
        with self.assertRaises(candidate.CandidateReadDenied): verify(self.policy, observed, producer.evidence_digest(self.policy))
        with self.assertRaises(candidate.CandidateReadDenied): verify(self.policy, observed, 'sha256:'+'0'*64)
        altered = replace(self.policy, candidate=replace(self.c, observer_run_id=105))
        with self.assertRaises(candidate.CandidateReadDenied): verify(altered, observed, producer.evidence_digest(altered))

    def test_attempt_pr_and_association_drift_fail_closed(self):
        for scenario in ('latest', 'after', 'fork', 'retarget', 'ambiguous', 'closed', 'sha'):
            def mutate(path, q, value, t):
                if scenario == 'latest' and path.endswith('/runs/102'): value['run_attempt'] = 3
                if scenario == 'after' and '/pulls/23' in path and t.pr_reads == 2: value['head']['sha'] = 'b'*40
                if scenario == 'fork' and '/pulls/23' in path: value['head']['repo'] = {'id': 999, 'full_name': 'fork/repo'}
                if scenario == 'retarget' and '/pulls/23' in path: value['base']['ref'] = 'other'
                if scenario == 'ambiguous' and path.endswith('/runs/102'): value['pull_requests'].append(value['pull_requests'][0])
                if scenario == 'closed' and '/pulls/23' in path: value['state'] = 'closed'
                if scenario == 'sha' and path.endswith('/attempts/2'): value['head_sha'] = 'b'*40
                return value
            verify, observed, _ = self.make(mutate=mutate)
            with self.subTest(scenario=scenario), self.assertRaises(candidate.CandidateReadDenied):
                verify(self.policy, observed, producer.evidence_digest(self.policy))

    def test_job_pagination_and_workflow_errors_denied(self):
        for scenario in ('extra', 'duplicate', 'workflow', 'job'):
            def mutate(path, q, value, t):
                if scenario == 'extra' and path.endswith('/jobs') and q.get('page') == ['2']:
                    value['jobs'] = [{'id': 999}]
                if scenario == 'duplicate' and path.endswith('/jobs') and q.get('page') == ['1']:
                    value['jobs'].append(value['jobs'][0]); value['total_count'] += 1
                if scenario == 'workflow' and '/observer.yml' in path: value['content'] = base64.b64encode(b'changed').decode()
                if scenario == 'job' and path.endswith('/jobs') and q.get('page') == ['1']: value['jobs'][0]['conclusion'] = 'failure'
                return value
            verify, observed, _ = self.make(mutate=mutate)
            with self.subTest(scenario=scenario), self.assertRaises(candidate.CandidateReadDenied):
                verify(self.policy, observed, producer.evidence_digest(self.policy))

    def test_changes_during_link_authority_are_rechecked(self):
        for scenario in ('observer-attempt', 'pr-head', 'observer-job', 'workflow', 'controller-attempt'):
            after = [False]
            def authority(*_):
                after[0] = True
                return True
            def mutate(path, query, value, _):
                if not after[0]:
                    return value
                if scenario == 'observer-attempt' and path.endswith('/runs/102'):
                    value['run_attempt'] = 3
                if scenario == 'pr-head' and path.endswith('/pulls/23'):
                    value['head']['sha'] = 'b' * 40
                if scenario == 'observer-job' and path.endswith('/runs/102/attempts/2/jobs') and query.get('page') == ['1']:
                    value['jobs'][0]['conclusion'] = 'failure'
                if scenario == 'workflow' and '/observer.yml' in path:
                    value['content'] = base64.b64encode(b'changed').decode()
                return value
            verify, observed, transport = self.make(mutate=mutate, authority=authority)
            def controller_mutate(path, query, value, _):
                if after[0] and scenario == 'controller-attempt' and path.endswith('/runs/14'):
                    value['run_attempt'] = 3
                return value
            transport.mutate = controller_mutate
            with self.subTest(scenario=scenario), self.assertRaises(candidate.CandidateReadDenied):
                verify(self.policy, observed, producer.evidence_digest(self.policy))

    def test_completed_producer_uses_fresh_association_adapter(self):
        import producer_in_progress
        calls = []
        verify, _, _ = self.make(authority=lambda *args: calls.append(args) or True)
        witness = self.f.sign(self.policy)
        with mock.patch.object(producer_in_progress, '_verify_artifact'):
            self.assertTrue(producer.verify_provenance(self.f.data, self.policy, witness,
                reader=verify._reader, credential=self.f.credential, verify_execution_graph=lambda *_: True,
                verify_candidate_association=verify, openssl=self.f.openssl))
        self.assertEqual(len(calls), 2)

    def test_authority_exceptions_do_not_expose_secret(self):
        def fail(*_): raise RuntimeError('synthetic-sensitive-value')
        verify, observed, _ = self.make(authority=fail)
        try:
            verify(self.policy, observed, producer.evidence_digest(self.policy))
        except candidate.CandidateReadDenied:
            self.assertNotIn('synthetic-sensitive-value', traceback.format_exc())
        else:
            self.fail('Expected denial')


if __name__ == '__main__': unittest.main()
