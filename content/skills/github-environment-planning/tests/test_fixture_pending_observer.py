import copy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release-protection'))
import fixture_pending_observer as observer
from fixture_release_intake import VerifiedAttempt
from fixture_runtime import PendingRejection


class Transport:
    def __init__(self, entries): self.entries = entries
    def get(self, path):
        value = self.entries[path]
        return 200, {}, json.dumps(value).encode()


class ObserverTests(unittest.TestCase):
    def setUp(self):
        self.cfg = observer.ObserverConfig('https://api.github.com', 'owner', 'repo', 123, 'main', 42,
            '.github/workflows/release.yml', 'push', 5, 'release', 6)
        self.prefix = '/repos/owner/repo'
        self.sha = 'a' * 40
        run = {'id': 7, 'run_attempt': 1, 'workflow_id': 42, 'path': self.cfg.workflow_path,
               'event': 'push', 'head_branch': 'main', 'head_sha': self.sha, 'status': 'in_progress',
               'conclusion': None, 'repository': {'id': 123}, 'head_repository': {'id': 123}}
        self.entries = {self.prefix: {'id': 123, 'full_name': 'owner/repo', 'private': False, 'default_branch': 'main'},
            self.prefix + '/actions/runs/7': run, self.prefix + '/actions/runs/7/attempts/1': copy.deepcopy(run),
            self.prefix + '/deployments/8': {'id': 8, 'sha': self.sha, 'ref': 'main', 'environment': 'release'},
            self.prefix + '/deployments/8/statuses?per_page=100': [{'state': 'waiting', 'log_url': 'https://github.com/owner/repo/actions/runs/7/job/9'}],
            self.prefix + '/actions/runs/7/attempts/1/jobs?per_page=100': {'total_count': 1, 'jobs': [
                {'id': 9, 'run_id': 7, 'run_attempt': 1, 'status': 'waiting', 'conclusion': None, 'head_sha': self.sha,
                 'check_run_url': 'https://api.github.com/repos/owner/repo/check-runs/10'}]},
            self.prefix + '/actions/runs/7/pending_deployments': [{'environment': {'id': 5, 'name': 'release'}}]}
        self.tool = observer.PublicFixtureObserver(self.cfg, transport=Transport(self.entries))
        self.attempt = VerifiedAttempt(123, 7, 1, 8, self.sha, 'refs/heads/main', 'push')
        self.pending = PendingRejection(123, 5, 'release', 6, 7, 1, 8, 9, 10, 42, self.sha, 'b' * 64)

    def test_matching_evidence(self):
        self.assertEqual(self.tool.verify_webhook_attempt(self.attempt), self.attempt)
        self.assertEqual(self.tool.verify_pending(self.pending), self.pending)

    def test_exact_workflow_suffix_and_waiting_run(self):
        for suffix in ('', '@main', '@refs/heads/main'):
            for path in ('/actions/runs/7', '/actions/runs/7/attempts/1'):
                self.entries[self.prefix + path]['path'] = self.cfg.workflow_path + suffix
                self.entries[self.prefix + path]['status'] = 'waiting'
            self.assertEqual(self.tool.verify_pending(self.pending), self.pending)

    def test_unreviewed_workflow_suffix_and_job_state_denied(self):
        run = self.entries[self.prefix + '/actions/runs/7']
        job = self.entries[self.prefix + '/actions/runs/7/attempts/1/jobs?per_page=100']['jobs'][0]
        original_run, original_job = copy.deepcopy(run), copy.deepcopy(job)
        for path in (self.cfg.workflow_path + '@refs/heads/other', self.cfg.workflow_path + '@other',
                     self.cfg.workflow_path + '@refs/heads/main-extra'):
            run['path'] = path
            with self.assertRaises(observer.ObservationError): self.tool.verify_pending(self.pending)
        run.clear(); run.update(original_run)
        for mutate in (lambda x: x.update(status='in_progress'), lambda x: x.pop('conclusion'),
                       lambda x: x.update(conclusion='success'), lambda x: x.update(head_sha='b' * 40),
                       lambda x: x.pop('head_sha')):
            job.clear(); job.update(copy.deepcopy(original_job)); mutate(job)
            with self.assertRaises(observer.ObservationError): self.tool.verify_pending(self.pending)

    def test_bad_observations_fail_closed(self):
        mutations = [
            (self.prefix, lambda v: v.update(id=124)),
            (self.prefix + '/actions/runs/7', lambda v: v.update(run_attempt=2)),
            (self.prefix + '/actions/runs/7/attempts/1', lambda v: v.update(head_sha='b' * 40)),
            (self.prefix + '/deployments/8', lambda v: v.update(environment='other')),
            (self.prefix + '/deployments/8/statuses?per_page=100', lambda v: v.append({'state': 'success'})),
            (self.prefix + '/actions/runs/7/attempts/1/jobs?per_page=100', lambda v: v['jobs'][0].update(check_run_url='wrong')),
            (self.prefix + '/actions/runs/7/pending_deployments', lambda v: v.append(copy.deepcopy(v[0]))),
        ]
        original = copy.deepcopy(self.entries)
        for path, mutate in mutations:
            with self.subTest(path=path):
                self.entries.clear(); self.entries.update(copy.deepcopy(original)); mutate(self.entries[path])
                with self.assertRaises(observer.ObservationError): self.tool.verify_pending(self.pending)

    def test_pagination_404_and_origin_fail(self):
        class Bad:
            def __init__(self, status, headers): self.status, self.headers = status, headers
            def get(self, path): return self.status, self.headers, b'{}'
        for status, headers in [(404, {}), (200, {'Link': '<x>; rel="next"'})]:
            with self.assertRaises(observer.ObservationError):
                observer.PublicFixtureObserver(self.cfg, transport=Bad(status, headers)).verify_pending(self.pending)
        with self.assertRaises(observer.ObservationError):
            observer.PublicFixtureObserver(observer.ObserverConfig('https://evil.example', *tuple(self.cfg.__dict__.values())[1:]))

if __name__ == '__main__': unittest.main()
