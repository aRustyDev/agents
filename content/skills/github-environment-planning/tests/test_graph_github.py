import base64
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release-protection'))
import graph_github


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


if __name__ == '__main__':
    unittest.main()
