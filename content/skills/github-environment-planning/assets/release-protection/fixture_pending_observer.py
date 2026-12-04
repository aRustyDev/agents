"""Sample public fixture state for a pending rejection; not a production fence.

Only the exact public github.com fixture is supported. Reads are not atomic and
cannot exclude concurrent actors, subsequent changes, or GitHub request races.
"""
from dataclasses import dataclass
import http.client
import json
import re
import ssl

from fixture_release_intake import VerifiedAttempt
from fixture_runtime import PendingRejection


class ObservationError(RuntimeError):
    """Fixture evidence unavailable or ambiguous."""


@dataclass(frozen=True)
class ObserverConfig:
    origin: str
    owner: str
    repo: str
    repository_id: int
    default_branch: str
    workflow_id: int
    workflow_path: str
    event: str
    environment_id: int
    environment: str
    installation_id: int


def _positive(value):
    return type(value) is int and 0 < value < 2**63


def _unique(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError('duplicate field')
        out[key] = value
    return out


class PublicGitHubTransport:
    """One TLS GET; no credentials, proxy, redirects or automatic retries."""
    def get(self, path):
        if type(path) is not str or not re.fullmatch(r'/[A-Za-z0-9_./?=&-]+', path):
            raise ObservationError('Invalid path')
        conn = http.client.HTTPSConnection('api.github.com', timeout=10, context=ssl.create_default_context())
        try:
            conn.request('GET', path, headers={'Accept': 'application/vnd.github+json',
                'User-Agent': 'issue-868-public-fixture', 'X-GitHub-Api-Version': '2022-11-28'})
            with conn.getresponse() as response:
                body = response.read(2 * 1024 * 1024 + 1)
                return response.status, dict(response.getheaders()), body
        finally:
            conn.close()


class PublicFixtureObserver:
    def __init__(self, config, *, transport=None):
        if (type(config) is not ObserverConfig or config.origin != 'https://api.github.com'
                or not all(_positive(x) for x in (config.repository_id, config.workflow_id,
                                                   config.environment_id, config.installation_id))
                or any(type(x) is not str or not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}', x)
                       or x in ('.', '..') for x in (config.owner, config.repo, config.default_branch))
                or type(config.workflow_path) is not str
                or not re.fullmatch(r'\.github/workflows/[A-Za-z0-9_.-]+\.ya?ml', config.workflow_path)
                or type(config.environment) is not str or not re.fullmatch(r'[A-Za-z0-9_. -]{1,100}', config.environment)
                or config.event != 'push'):
            raise ObservationError('Invalid fixture configuration')
        self.config = config
        self._transport = transport if transport is not None else PublicGitHubTransport()
        self._prefix = f'/repos/{config.owner}/{config.repo}'

    def _get(self, path):
        status, headers, data = self._transport.get(path)
        if (type(status) is not int or status != 200 or type(headers) is not dict or type(data) is not bytes
                or not 0 < len(data) <= 2 * 1024 * 1024
                or any(str(k).lower() == 'link' for k in headers)):
            raise ObservationError('Unavailable or paginated evidence')
        return json.loads(data.decode('utf-8'), object_pairs_hook=_unique,
                          parse_constant=lambda _: (_ for _ in ()).throw(ValueError('constant')))

    def _repo(self):
        cfg = self.config
        repo = self._get(self._prefix)
        if (type(repo) is not dict or type(repo.get('id')) is not int or repo['id'] != cfg.repository_id
                or repo.get('full_name') != f'{cfg.owner}/{cfg.repo}' or repo.get('private') is not False
                or repo.get('default_branch') != cfg.default_branch):
            raise ObservationError('Repository mismatch')

    def _run(self, run_id, sha):
        cfg = self.config
        for suffix in ('', '/attempts/1'):
            run = self._get(f'{self._prefix}/actions/runs/{run_id}{suffix}')
            if (type(run) is not dict or type(run.get('id')) is not int or run['id'] != run_id
                    or type(run.get('run_attempt')) is not int or run['run_attempt'] != 1
                    or type(run.get('workflow_id')) is not int or run['workflow_id'] != cfg.workflow_id
                    or run.get('path') not in (cfg.workflow_path, cfg.workflow_path + '@' + cfg.default_branch,
                                               cfg.workflow_path + '@refs/heads/' + cfg.default_branch)
                    or run.get('event') != cfg.event
                    or run.get('head_branch') != cfg.default_branch or run.get('head_sha') != sha
                    or run.get('status') not in ('waiting', 'in_progress') or run.get('conclusion') is not None
                    or type(run.get('repository')) is not dict or type(run['repository'].get('id')) is not int
                    or run['repository']['id'] != cfg.repository_id
                    or type(run.get('head_repository')) is not dict or type(run['head_repository'].get('id')) is not int
                    or run['head_repository']['id'] != cfg.repository_id):
                raise ObservationError('Run mismatch')

    def _deployment(self, deployment_id, run_id, sha, job_id=None):
        cfg = self.config
        deployment = self._get(f'{self._prefix}/deployments/{deployment_id}')
        if (type(deployment) is not dict or type(deployment.get('id')) is not int or deployment['id'] != deployment_id
                or deployment.get('sha') != sha or deployment.get('ref') not in (cfg.default_branch, 'refs/heads/' + cfg.default_branch)
                or deployment.get('environment') != cfg.environment):
            raise ObservationError('Deployment mismatch')
        statuses = self._get(f'{self._prefix}/deployments/{deployment_id}/statuses?per_page=100')
        if type(statuses) is not list or not statuses or len(statuses) >= 100:
            raise ObservationError('Invalid deployment statuses')
        # A later status can supersede waiting; no timestamp-order assumptions.
        if len(statuses) != 1 or type(statuses[0]) is not dict or statuses[0].get('state') != 'waiting':
            raise ObservationError('Deployment not uniquely waiting')
        url = statuses[0].get('log_url')
        pattern = rf'https://github\.com/{re.escape(cfg.owner)}/{re.escape(cfg.repo)}/actions/runs/{run_id}/job/([1-9][0-9]*)'
        match = re.fullmatch(pattern, url) if type(url) is str else None
        if not match or (job_id is not None and int(match.group(1)) != job_id):
            raise ObservationError('Deployment job mismatch')
        return int(match.group(1))

    def _observe(self, run_id, deployment_id, sha, job_id=None, check_id=None):
        self._repo()
        self._run(run_id, sha)
        found_job = self._deployment(deployment_id, run_id, sha, job_id)
        listing = self._get(f'{self._prefix}/actions/runs/{run_id}/attempts/1/jobs?per_page=100')
        if (type(listing) is not dict or type(listing.get('total_count')) is not int
                or type(listing.get('jobs')) is not list or listing['total_count'] != len(listing['jobs'])
                or not 0 < len(listing['jobs']) < 100):
            raise ObservationError('Invalid jobs')
        jobs = [j for j in listing['jobs'] if type(j) is dict and type(j.get('id')) is int and j['id'] == found_job]
        check_url = f'https://api.github.com{self._prefix}/check-runs/{check_id}' if check_id is not None else None
        if (len(jobs) != 1 or jobs[0].get('status') != 'waiting'
                or 'conclusion' not in jobs[0] or jobs[0]['conclusion'] is not None
                or jobs[0].get('head_sha') != sha
                or type(jobs[0].get('run_id')) is not int or jobs[0]['run_id'] != run_id
                or type(jobs[0].get('run_attempt')) is not int or jobs[0]['run_attempt'] != 1
                or (check_url is not None and jobs[0].get('check_run_url') != check_url)):
            raise ObservationError('Job mismatch')
        pending = self._get(f'{self._prefix}/actions/runs/{run_id}/pending_deployments')
        if type(pending) is not list or len(pending) != 1 or type(pending[0]) is not dict:
            raise ObservationError('Pending environment ambiguous')
        env = pending[0].get('environment')
        if (type(env) is not dict or type(env.get('id')) is not int or env['id'] != self.config.environment_id
                or env.get('name') != self.config.environment):
            raise ObservationError('Pending environment mismatch')

    def verify_webhook_attempt(self, expected):
        try:
            if (type(expected) is not VerifiedAttempt or expected.repository_id != self.config.repository_id
                    or not all(_positive(x) for x in (expected.repository_id, expected.run_id, expected.deployment_id))
                    or type(expected.attempt) is not int or expected.attempt != 1
                    or type(expected.sha) is not str or not re.fullmatch(r'[0-9a-f]{40}', expected.sha)
                    or expected.ref != 'refs/heads/' + self.config.default_branch or expected.event != self.config.event):
                raise ObservationError('Invalid attempt')
            self._observe(expected.run_id, expected.deployment_id, expected.sha)
            return expected
        except Exception:
            raise ObservationError('Fixture observation unavailable') from None

    def verify_pending(self, expected):
        try:
            if (type(expected) is not PendingRejection or expected.repository_id != self.config.repository_id
                    or expected.environment_id != self.config.environment_id or expected.environment != self.config.environment
                    or expected.installation_id != self.config.installation_id or expected.workflow_id != self.config.workflow_id
                    or type(expected.attempt) is not int or expected.attempt != 1
                    or not all(_positive(x) for x in (expected.run_id, expected.deployment_id, expected.protected_job_id,
                                                       expected.protected_check_run_id))
                    or type(expected.source_sha) is not str or not re.fullmatch(r'[0-9a-f]{40}', expected.source_sha)
                    or type(expected.delivery_digest) is not str or not re.fullmatch(r'[0-9a-f]{64}', expected.delivery_digest)):
                raise ObservationError('Invalid pending identity')
            self._observe(expected.run_id, expected.deployment_id, expected.source_sha,
                          expected.protected_job_id, expected.protected_check_run_id)
            return expected
        except Exception:
            raise ObservationError('Fixture observation unavailable') from None
