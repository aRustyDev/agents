import base64
import hashlib
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

path = Path(__file__).resolve().parents[1] / 'assets/release-protection/fixture_bootstrap_collect.py'
spec = importlib.util.spec_from_file_location('collector', path)
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)
SHA = 'a' * 40
DATA = b'reviewed workflow'
DIGEST = hashlib.sha256(DATA).hexdigest()


def responses():
    run = {'id': 12, 'run_attempt': 1, 'workflow_id': c.WORKFLOW_ID, 'path': c.PATH,
           'head_sha': SHA, 'head_branch': 'main', 'event': 'push',
           'repository': {'id': c.REPO_ID}, 'head_repository': {'id': c.REPO_ID}, 'check_suite_id': 33}
    jobs = []
    for job_id, name in enumerate(c.NAMES, 40):
        jobs.append({'id': job_id, 'name': name, 'run_id': 12, 'run_attempt': 1, 'head_sha': SHA,
                     'check_run_url': f'{c.ORIGIN}{c.PREFIX}/check-runs/{job_id}',
                     'status': 'completed', 'conclusion': 'skipped', 'runner_id': None,
                     'runner_name': None, 'steps': []})
    return {'/actions/runs/12/attempts/1': run,
            f'/contents/{c.PATH}?ref={SHA}': {'encoding': 'base64', 'content': base64.b64encode(DATA).decode()},
            '/actions/runs/12/attempts/1/jobs?per_page=100': {'total_count': 2, 'jobs': jobs},
            '/check-runs/40': {'id': 40, 'head_sha': SHA, 'check_suite': {'id': 33}},
            '/check-runs/41': {'id': 41, 'head_sha': SHA, 'check_suite': {'id': 33}}}


class CollectorTests(unittest.TestCase):
    def run_collect(self, data, log=b''):
        with patch.object(c, 'read_json', side_effect=lambda p: data[p]), patch.object(c, 'get', return_value=log):
            return c.collect(12, 1, SHA, DIGEST)

    def test_marker_must_be_exact_output_line(self):
        self.assertFalse(c.marker_seen(b"2026-01-01T00:00:00Z echo 'issue-868-bootstrap-canary-present'\n"))
        self.assertFalse(c.marker_seen(b'2026-01-01T00:00:00Z prefix issue-868-bootstrap-canary-present\n'))
        self.assertTrue(c.marker_seen(b'2026-01-01T00:00:00.123Z issue-868-bootstrap-canary-present\n'))

    def test_skipped_without_runner_is_observation(self):
        self.assertEqual(self.run_collect(responses())['jobs'][1]['marker'], 'observed_skipped_without_runner')

    def test_missing_runner_alone_and_missing_logs_are_inconclusive(self):
        data = responses()
        data['/actions/runs/12/attempts/1/jobs?per_page=100']['jobs'][1]['conclusion'] = 'failure'
        with patch.object(c, 'read_json', side_effect=lambda p: data[p]), patch.object(c, 'get', side_effect=c.EvidenceError()):
            self.assertEqual(c.collect(12, 1, SHA, DIGEST)['jobs'][1]['marker'], 'inconclusive')

    def test_running_job_marker_and_echo(self):
        data = responses()
        job = data['/actions/runs/12/attempts/1/jobs?per_page=100']['jobs'][1]
        job['conclusion'] = 'success'
        job['runner_id'] = 123
        job['steps'] = [{'name': 'Verify disposable marker', 'status': 'completed', 'conclusion': 'success'}]
        self.assertEqual(self.run_collect(data, b"2026-01-01T00:00:00Z echo 'issue-868-bootstrap-canary-present'\n")['jobs'][1]['marker'], 'inconclusive')
        self.assertEqual(self.run_collect(data, b'2026-01-01T00:00:00Z issue-868-bootstrap-canary-present\n')['jobs'][1]['marker'], 'observed_exact_marker')

    def test_missing_runner_fields_are_not_confirmed_absent(self):
        data = responses()
        del data['/actions/runs/12/attempts/1/jobs?per_page=100']['jobs'][1]['runner_id']
        self.assertEqual(self.run_collect(data)['jobs'][1]['marker'], 'inconclusive')

    def test_missing_suite_rejected(self):
        data = responses()
        data['/actions/runs/12/attempts/1']['check_suite_id'] = None
        data['/check-runs/40']['check_suite']['id'] = None
        with self.assertRaises(c.EvidenceError): self.run_collect(data)

    def test_partial_attempt_and_empty_listing(self):
        for count in (0, 1):
            data = responses()
            listing = data['/actions/runs/12/attempts/1/jobs?per_page=100']
            listing['jobs'] = listing['jobs'][:count]
            listing['total_count'] = count
            result = self.run_collect(data)
            self.assertEqual(result['jobs'][1]['observation'], 'absent_from_attempt_listing')

    def test_distinct_check_run_id_and_canonical_url(self):
        data = responses()
        job = data['/actions/runs/12/attempts/1/jobs?per_page=100']['jobs'][1]
        job['check_run_url'] = c.ORIGIN + c.PREFIX + '/check-runs/99'
        data['/check-runs/99'] = {'id': 99, 'head_sha': SHA, 'check_suite': {'id': 33}}
        result = self.run_collect(data)
        self.assertEqual((result['jobs'][1]['job_id'], result['jobs'][1]['check_run_id']), (41, 99))
        job['check_run_url'] += '?x=1'
        with self.assertRaises(c.EvidenceError): self.run_collect(data)

    def test_marker_requires_unique_successful_step(self):
        log = b'2026-01-01T00:00:00Z issue-868-bootstrap-canary-present\n'
        for steps in ([], [{'name': 'Verify disposable marker', 'status': 'completed', 'conclusion': 'failure'}],
                      [{'name': 'Verify disposable marker', 'status': 'completed', 'conclusion': 'success'}] * 2):
            data = responses()
            job = data['/actions/runs/12/attempts/1/jobs?per_page=100']['jobs'][1]
            job['conclusion'], job['steps'] = 'success', steps
            self.assertEqual(self.run_collect(data, log)['jobs'][1]['marker'], 'inconclusive')

    def test_duplicate_and_unexpected_names_rejected(self):
        for name in (c.NAMES[0], 'other'):
            data = responses()
            data['/actions/runs/12/attempts/1/jobs?per_page=100']['jobs'][1]['name'] = name
            with self.assertRaises(c.EvidenceError): self.run_collect(data)

    def test_timeout_is_inconclusive_for_logs(self):
        data = responses()
        job = data['/actions/runs/12/attempts/1/jobs?per_page=100']['jobs'][1]
        job['conclusion'] = 'success'
        job['steps'] = [{'name': 'Verify disposable marker', 'status': 'completed', 'conclusion': 'success'}]
        with patch.object(c, 'read_json', side_effect=lambda p: data[p]), patch.object(c.subprocess, 'run', side_effect=c.subprocess.TimeoutExpired('gh', 30)):
            self.assertEqual(c.collect(12, 1, SHA, DIGEST)['jobs'][1]['marker'], 'inconclusive')

    def test_rejects_wrong_attempt_digest_and_check_suite(self):
        for change in ('attempt', 'digest', 'suite'):
            data = responses()
            if change == 'attempt': data['/actions/runs/12/attempts/1']['run_attempt'] = 2
            if change == 'digest': data[f'/contents/{c.PATH}?ref={SHA}']['content'] = base64.b64encode(b'other').decode()
            if change == 'suite': data['/check-runs/41']['check_suite']['id'] = 34
            with self.subTest(change=change), self.assertRaises(c.EvidenceError):
                self.run_collect(data)

    def test_rejects_incomplete_jobs(self):
        data = responses()
        data['/actions/runs/12/attempts/1/jobs?per_page=100']['total_count'] = 3
        with self.assertRaises(c.EvidenceError): self.run_collect(data)


if __name__ == '__main__':
    unittest.main()
