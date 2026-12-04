import base64
from pathlib import Path
import subprocess
import sys
import traceback
import unittest
from unittest import mock
from urllib import error

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release-protection'))
import graph_github
import app_host


class Response:
    def __init__(self, body, status=200):
        self.body = body
        self.status = status

    def __enter__(self): return self
    def __exit__(self, *args): pass
    def read(self, limit): return self.body[:limit]


class GraphGitHubTests(unittest.TestCase):
    def setUp(self):
        self.reader = graph_github.GitHubGraphReader('https://api.github.com', 'acme', 'repo', 12, 'test-token')
        self.repo = {'id': 12}

    @staticmethod
    def job(number, run_id=42, attempt=1):
        return {'id': number, 'run_id': run_id, 'run_attempt': attempt, 'name': f'job-{number}'}

    def test_exact_attempt_paginates_and_returns_every_job(self):
        first = [self.job(i) for i in range(1, 101)]
        last = [self.job(101)]
        with mock.patch.object(self.reader, '_get', side_effect=[self.repo,
                               {'total_count': 101, 'jobs': first},
                               {'total_count': 101, 'jobs': last}]) as get:
            result = self.reader.list_jobs(42, 1)
        self.assertEqual(result.total_count, 101)
        self.assertEqual(result.jobs, tuple(first + last))
        self.assertTrue(result.complete)
        self.assertEqual(get.call_args_list[1:], [
            mock.call('/actions/runs/42/attempts/1/jobs', {'per_page': 100, 'page': 1}),
            mock.call('/actions/runs/42/attempts/1/jobs', {'per_page': 100, 'page': 2})])

    def test_incomplete_duplicate_changing_or_wrong_attempt_pages_fail_closed(self):
        first = [self.job(i) for i in range(1, 101)]
        scenarios = [
            [{'total_count': 101, 'jobs': first[:2]}],
            [{'total_count': 101, 'jobs': first}, {'total_count': 101, 'jobs': [first[0]]}],
            [{'total_count': 101, 'jobs': first}, {'total_count': 102, 'jobs': [self.job(101)]}],
            [{'total_count': 101, 'jobs': first}, {'total_count': 101, 'jobs': [self.job(101, attempt=2)]}],
            [{'total_count': 1, 'jobs': [self.job(True)]}],
            [{'total_count': True, 'jobs': []}],
        ]
        for pages in scenarios:
            with self.subTest(pages=len(pages), last=pages[-1]['total_count']):
                with mock.patch.object(self.reader, '_get', side_effect=[self.repo] + pages):
                    with self.assertRaises(graph_github.GraphGitHubError):
                        self.reader.list_jobs(42, 1)

    def test_strict_job_limit_rejects_count_or_extra_data_without_later_pages(self):
        reader = graph_github.GitHubGraphReader('https://api.github.com', 'acme', 'repo', 12,
                                               'test-token', max_jobs=2)
        for result in ({'total_count': 3, 'jobs': [self.job(1), self.job(2)]},
                       {'total_count': 2, 'jobs': [self.job(1), self.job(2), self.job(3)]}):
            with self.subTest(result=result), mock.patch.object(reader, '_get', side_effect=[self.repo, result]) as get:
                with self.assertRaises(graph_github.GraphGitHubError):
                    reader.list_jobs(42, 1)
                self.assertEqual(get.call_count, 2)  # Repository plus first jobs page only.
        for bad in (True, 0, -1, 1.5, '2', graph_github.PAGE_SIZE * graph_github.MAX_PAGES + 1):
            with self.subTest(max_jobs=bad), self.assertRaises(graph_github.GraphGitHubError):
                graph_github.GitHubGraphReader('https://api.github.com', 'acme', 'repo', 12,
                                              'test-token', max_jobs=bad)

    def test_strict_job_limit_rejects_increasing_count_on_later_page(self):
        with mock.patch.object(graph_github, 'PAGE_SIZE', 1):
            reader = graph_github.GitHubGraphReader('https://api.github.com', 'acme', 'repo', 12,
                                                   'test-token', max_jobs=2)
            with mock.patch.object(reader, '_get', side_effect=[self.repo,
                    {'total_count': 2, 'jobs': [self.job(1)]},
                    {'total_count': 3, 'jobs': [self.job(2)]}]) as get:
                with self.assertRaises(graph_github.GraphGitHubError):
                    reader.list_jobs(42, 1)
                self.assertEqual(get.call_count, 3)  # No third jobs page.
            with mock.patch.object(reader, '_get', side_effect=[self.repo,
                    {'total_count': 2, 'jobs': [self.job(1)]},
                    {'total_count': 2, 'jobs': [self.job(2)]}]):
                self.assertEqual(len(reader.list_jobs(42, 1).jobs), 2)

    def test_invalid_repository_and_typed_ids_are_rejected(self):
        for run_id, attempt in [(True, 1), (42, True), (0, 1), (42, 0)]:
            with self.subTest(run=run_id, attempt=attempt), self.assertRaises(graph_github.GraphGitHubError):
                self.reader.list_jobs(run_id, attempt)
        with mock.patch.object(self.reader, '_get', return_value={'id': True}):
            with self.assertRaises(graph_github.GraphGitHubError):
                self.reader.list_jobs(42, 1)
        for origin, owner, repo, identifier in [('http://api.github.com', 'a', 'b', 12),
                                                ('https://api.github.com:bad', 'a', 'b', 12),
                                                ('https://api.github.com', '..', 'b', 12),
                                                ('https://api.github.com', 'a', 'b', True)]:
            with self.subTest(origin=origin, owner=owner), self.assertRaises(graph_github.GraphGitHubError):
                graph_github.GitHubGraphReader(origin, owner, repo, identifier, 'token')

    def test_immutable_workflow_bytes_are_decoded_and_size_checked(self):
        body = b'name: fixture\n'
        path = '.github/workflows/release.yml'
        sha = 'a' * 40
        response = {'type': 'file', 'path': path, 'encoding': 'base64', 'size': len(body),
                    'content': base64.b64encode(body).decode() + '\n'}
        with mock.patch.object(self.reader, '_get', side_effect=[self.repo, response]) as get:
            self.assertEqual(self.reader.read_workflow(path, sha), body)
        get.assert_called_with('/contents/' + path, {'ref': sha})
        for mutation in ({'path': '.github/workflows/other.yml'}, {'size': len(body) + 1},
                         {'encoding': 'none'}, {'type': 'symlink'}, {'content': '@@@='},
                         {'size': True}, {'size': graph_github.MAX_WORKFLOW + 1}):
            with self.subTest(mutation=mutation), mock.patch.object(self.reader, '_get',
                    side_effect=[self.repo, {**response, **mutation}]):
                with self.assertRaises(graph_github.GraphGitHubError):
                    self.reader.read_workflow(path, sha)
        for bad_path, bad_sha in [('../secret.yml', sha), (path, 'main'), (path, 'A' * 40)]:
            with self.subTest(path=bad_path), self.assertRaises(graph_github.GraphGitHubError):
                self.reader.read_workflow(bad_path, bad_sha)

    def test_http_redirect_oversize_and_bad_json_fail_closed(self):
        with self.assertRaises(graph_github.GraphGitHubError):
            graph_github._NoRedirect().redirect_request(None, None, 302, '', {}, 'https://attacker.example')
        for body, status in [(b'{' , 200), (b'{}', 302), (b'x' * (graph_github.MAX_JSON + 1), 200)]:
            with self.subTest(status=status, size=len(body)):
                self.reader.opener = mock.Mock()
                self.reader.opener.open.return_value = Response(body, status)
                with self.assertRaises(graph_github.GraphGitHubError):
                    self.reader._get('')

    def test_transport_and_host_wrapper_tracebacks_hide_untrusted_credential(self):
        secret = 'synthetic-credential-in-transport-error'
        opener = mock.Mock()
        for failure in (error.URLError(secret), OSError(secret), graph_github.GraphGitHubError(secret)):
            with self.subTest(failure=type(failure).__name__):
                opener.open.side_effect = failure
                self.reader.opener = opener
                try:
                    self.reader._get('')
                except graph_github.GraphGitHubError as exc:
                    rendered = ''.join(traceback.format_exception(type(exc), exc, exc.__traceback__))
                else:
                    self.fail('unavailable graph read was accepted')
                self.assertNotIn(secret, rendered)
                client = app_host.GitHubClient('https://api.github.com', 'test-token')
                client.opener = opener
                try:
                    client.list_attempt_jobs('acme', 'repo', 12, 42, 1)
                except app_host.HostError as exc:
                    rendered = ''.join(traceback.format_exception(type(exc), exc, exc.__traceback__))
                else:
                    self.fail('unavailable jobs read was accepted')
                self.assertNotIn(secret, rendered)
        # Exercise the wrapper independently of the graph transport's own
        # sanitization, including an unexpected sensitive adapter message.
        client = app_host.GitHubClient('https://api.github.com', 'test-token')
        with mock.patch.object(graph_github.GitHubGraphReader, 'list_jobs',
                               side_effect=graph_github.GraphGitHubError(secret)):
            try:
                client.list_attempt_jobs('acme', 'repo', 12, 42, 1)
            except app_host.HostError as exc:
                rendered = ''.join(traceback.format_exception(type(exc), exc, exc.__traceback__))
            else:
                self.fail('graph adapter failure was accepted')
        self.assertNotIn(secret, rendered)

    def test_jwt_signing_failure_tracebacks_hide_subprocess_details(self):
        secret = 'synthetic-signing-key-detail'
        for failure in (OSError(secret), subprocess.CalledProcessError(1, ['openssl', secret])):
            with self.subTest(failure=type(failure).__name__), mock.patch.object(app_host.subprocess, 'run', side_effect=failure):
                try:
                    app_host.app_jwt('22', '/fixture/key')
                except app_host.HostError as exc:
                    rendered = ''.join(traceback.format_exception(type(exc), exc, exc.__traceback__))
                else:
                    self.fail('failed signing was accepted')
                self.assertNotIn(secret, rendered)


if __name__ == '__main__':
    unittest.main()
