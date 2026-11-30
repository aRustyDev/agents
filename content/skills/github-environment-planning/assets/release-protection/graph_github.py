"""Bounded, read-only GitHub adapters for workflow graph evidence.

This client is an adapter, not an OIDC verifier or an admission fence. Its
token, repository identity, and API origin are operator-controlled inputs.
"""
import base64
import binascii
import json
import re
from urllib import error, request
from urllib.parse import quote, urlencode, urlsplit

from graph_evidence import JobListing


MAX_JSON = 2 * 1024 * 1024
MAX_WORKFLOW = 1024 * 1024
PAGE_SIZE = 100
MAX_PAGES = 100


class GraphGitHubError(Exception):
    """Authoritative GitHub graph data is unavailable or inconsistent."""


class _NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise GraphGitHubError('GitHub API redirect rejected')


def _positive(value):
    return type(value) is int and value > 0


class GitHubGraphReader:
    """Read a complete attempt's jobs and workflow bytes at an immutable SHA."""

    def __init__(self, origin, owner, repo, repository_id, token, *, max_jobs=None):
        if max_jobs is None:
            max_jobs = PAGE_SIZE * MAX_PAGES
        if type(max_jobs) is not int or not 1 <= max_jobs <= PAGE_SIZE * MAX_PAGES:
            raise GraphGitHubError('Invalid maximum job count')
        if not isinstance(origin, str):
            raise GraphGitHubError('Invalid API origin')
        try:
            parsed = urlsplit(origin)
            port = parsed.port
        except ValueError as exc:
            raise GraphGitHubError('Invalid API origin') from exc
        if (parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password
                or parsed.query or parsed.fragment or parsed.path not in ('', '/api/v3')
                or (port is not None and not 1 <= port <= 65535)):
            raise GraphGitHubError('Invalid API origin')
        if (not all(isinstance(v, str) and re.fullmatch(r'[A-Za-z0-9_.-]+', v)
                    for v in (owner, repo)) or owner in ('.', '..') or repo in ('.', '..')
                or not _positive(repository_id)
                or not isinstance(token, str) or not re.fullmatch(r'[!-~]+', token)):
            raise GraphGitHubError('Invalid repository identity or API token')
        self.origin = origin.rstrip('/')
        self.prefix = '/repos/' + quote(owner, safe='') + '/' + quote(repo, safe='')
        self.repository_id = repository_id
        self.max_jobs = max_jobs
        self.token = token
        self.opener = request.build_opener(_NoRedirect())

    def _get(self, path, params=None):
        url = self.origin + self.prefix + path
        if params:
            url += '?' + urlencode(params)
        req = request.Request(url, headers={'Accept': 'application/vnd.github+json',
                                           'Authorization': 'Bearer ' + self.token,
                                           'X-GitHub-Api-Version': '2022-11-28',
                                           'User-Agent': 'repo-init-graph-evidence'})
        try:
            with self.opener.open(req, timeout=10) as response:
                data = response.read(MAX_JSON + 1)
                if response.status != 200 or len(data) > MAX_JSON:
                    raise GraphGitHubError('Invalid or oversized GitHub API response')
            return json.loads(data)
        except GraphGitHubError:
            raise
        except (error.URLError, TimeoutError, OSError, ValueError, UnicodeDecodeError) as exc:
            raise GraphGitHubError('GitHub API read failed') from exc

    def _repository(self):
        repo = self._get('')
        if not isinstance(repo, dict) or type(repo.get('id')) is not int or repo['id'] != self.repository_id:
            raise GraphGitHubError('Repository identity changed')

    def list_jobs(self, run_id, attempt):
        if not _positive(run_id) or not _positive(attempt):
            raise GraphGitHubError('Invalid run or attempt ID')
        self._repository()
        path = f'/actions/runs/{run_id}/attempts/{attempt}/jobs'
        jobs = []
        ids = set()
        expected = None
        for page in range(1, MAX_PAGES + 1):
            result = self._get(path, {'per_page': PAGE_SIZE, 'page': page})
            if not isinstance(result, dict):
                raise GraphGitHubError('Invalid jobs response')
            total = result.get('total_count')
            batch = result.get('jobs')
            if (type(total) is not int or total < 0 or total > self.max_jobs
                    or not isinstance(batch, list) or len(batch) > PAGE_SIZE
                    or len(batch) > total or len(jobs) + len(batch) > self.max_jobs
                    or (expected is not None and total != expected)):
                raise GraphGitHubError('Invalid or changing job count')
            expected = total
            for job in batch:
                if (not isinstance(job, dict) or not _positive(job.get('id'))
                        or job['id'] in ids or type(job.get('run_id')) is not int
                        or job['run_id'] != run_id or type(job.get('run_attempt')) is not int
                        or job['run_attempt'] != attempt):
                    raise GraphGitHubError('Duplicate or mismatched job identity')
                ids.add(job['id'])
                jobs.append(job)
            if len(jobs) == total:
                return JobListing(run_id, attempt, total, tuple(jobs), True)
            if len(jobs) > total or len(batch) != PAGE_SIZE:
                raise GraphGitHubError('Incomplete or inconsistent jobs pagination')
        raise GraphGitHubError('Jobs pagination limit exceeded')

    def read_workflow(self, path, sha):
        if (not isinstance(path, str) or not re.fullmatch(r'\.github/workflows/[A-Za-z0-9_.-]+\.ya?ml', path)
                or not isinstance(sha, str) or not re.fullmatch(r'[0-9a-f]{40}', sha)):
            raise GraphGitHubError('Invalid immutable workflow identity')
        self._repository()
        result = self._get('/contents/' + quote(path, safe='/'), {'ref': sha})
        if (not isinstance(result, dict) or result.get('type') != 'file' or result.get('path') != path
                or result.get('encoding') != 'base64' or type(result.get('size')) is not int
                or not 0 < result['size'] <= MAX_WORKFLOW or not isinstance(result.get('content'), str)):
            raise GraphGitHubError('Invalid workflow content response')
        content = result['content'].replace('\n', '').replace('\r', '')
        if len(content) > ((MAX_WORKFLOW + 2) // 3) * 4:
            raise GraphGitHubError('Oversized workflow content')
        try:
            decoded = base64.b64decode(content, validate=True)
        except (ValueError, binascii.Error) as exc:
            raise GraphGitHubError('Invalid workflow content encoding') from exc
        if len(decoded) != result['size']:
            raise GraphGitHubError('Truncated workflow content')
        return decoded
