"""Narrow, offline-composable workflow graph evidence; not an admission fence.

All adapters and configuration are host trust anchors, never webhook inputs.
See GRAPH.md for their mandatory contracts and qualification requirements.
"""
from dataclasses import dataclass
import hashlib
import re
import time
from urllib.parse import urlsplit


class GraphDenied(Exception):
    """Evidence is missing, inconsistent, or unavailable."""


@dataclass(frozen=True)
class GraphConfig:
    repository_id: int
    run_workflow_id: int
    workflow_ref: str
    workflow_path: str
    default_ref: str
    event: str
    audience: str
    preflight_job_name: str
    reviewed_sha256: tuple
    expected_job_names: tuple
    api_origin: str = 'https://api.github.com'


@dataclass(frozen=True)
class JobListing:
    """An adapter's complete, authenticated result for a single run attempt."""
    run_id: int
    attempt: int
    total_count: int
    jobs: tuple
    complete: bool


def _positive(value):
    return type(value) is int and value > 0


def _require(condition):
    if not condition:
        raise GraphDenied('Workflow graph evidence unavailable or inconsistent')


def valid_job_names(config):
    names = config.expected_job_names
    return (isinstance(names, tuple) and len(names) == 2
            and all(isinstance(name, str) and name and len(name) <= 255 for name in names)
            and len(set(names)) == 2 and config.preflight_job_name in names)


def _check_run_prefix(config):
    """Build the trusted repository's check-run URL prefix from host config."""
    _require(isinstance(config, GraphConfig) and isinstance(config.api_origin, str)
             and isinstance(config.workflow_ref, str) and isinstance(config.workflow_path, str)
             and isinstance(config.default_ref, str))
    try:
        origin = urlsplit(config.api_origin)
        port = origin.port
    except ValueError:
        raise GraphDenied('Invalid configured API origin') from None
    _require(origin.scheme == 'https' and origin.hostname and not origin.username and not origin.password
             and not origin.query and not origin.fragment and origin.path in ('', '/api/v3')
             and (port is None or 1 <= port <= 65535))
    match = re.fullmatch(r'([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)/'
                         + re.escape(config.workflow_path) + '@' + re.escape(config.default_ref),
                         config.workflow_ref)
    _require(match is not None and all(part not in ('.', '..') for part in match.groups()))
    return config.api_origin + '/repos/' + match.group(1) + '/' + match.group(2) + '/check-runs/'


def verify_listing(config, listing, run_id, attempt, check_id, head_sha, *, require_all,
                   expected_preflight_job_id=None):
    """Check a complete current job list, without claiming future graph closure."""
    _require(isinstance(head_sha, str) and re.fullmatch(r'[0-9a-f]{40}', head_sha)
             and valid_job_names(config) and isinstance(listing, JobListing) and listing.complete is True
             and type(listing.run_id) is int and listing.run_id == run_id
             and type(listing.attempt) is int and listing.attempt == attempt
             and isinstance(listing.jobs, tuple) and type(listing.total_count) is int
             and listing.total_count == len(listing.jobs) and len(listing.jobs) > 0)
    _require((type(check_id) is int and check_id > 0)
             or (isinstance(check_id, str) and re.fullmatch(r'[1-9][0-9]{0,19}', check_id)))
    check_prefix = _check_run_prefix(config)
    ids = set()
    check_urls = set()
    names = set()
    preflight = []
    protected = []
    for job in listing.jobs:
        _require(isinstance(job, dict) and _positive(job.get('id'))
                 and type(job.get('run_id')) is int and job['run_id'] == run_id
                 and type(job.get('run_attempt')) is int and job['run_attempt'] == attempt
                 and isinstance(job.get('head_sha'), str) and job['head_sha'] == head_sha
                 and isinstance(job.get('name'), str) and bool(job['name'])
                 and job['id'] not in ids and job['name'] not in names)
        check_url = job.get('check_run_url')
        _require(isinstance(check_url, str) and re.fullmatch(re.escape(check_prefix) + r'[1-9][0-9]{0,19}', check_url)
                 and check_url not in check_urls)
        ids.add(job['id'])
        check_urls.add(check_url)
        names.add(job['name'])
        if job['name'] == config.preflight_job_name:
            preflight.append(job)
        else:
            protected.append(job)
    expected = set(config.expected_job_names)
    _require(names <= expected and (not require_all or names == expected)
             and len(preflight) == 1 and preflight[0]['check_run_url'] == check_prefix + str(check_id))
    if expected_preflight_job_id is not None:
        _require(_positive(expected_preflight_job_id) and preflight[0]['id'] == expected_preflight_job_id)
    if require_all:
        _require(len(protected) == 1 and preflight[0].get('status') == 'completed'
                 and preflight[0].get('conclusion') == 'success'
                 and protected[0].get('status') == 'waiting'
                 and 'conclusion' in protected[0] and protected[0]['conclusion'] is None)
    return protected[0]['id'] if len(protected) == 1 else None


def verify_claim_binding(cfg, claims, snapshot, now):
    """Bind already verified claims before reading the GitHub job graph."""
    run_id = snapshot.get('run_id')
    attempt = snapshot.get('attempt')
    sha = snapshot.get('sha')
    _require(_positive(run_id) and type(attempt) is int and attempt == 1
             and type(snapshot.get('repository_id')) is int and snapshot['repository_id'] == cfg.repository_id
             and type(snapshot.get('workflow_id')) is int and snapshot['workflow_id'] == cfg.run_workflow_id
             and snapshot.get('workflow_path') == cfg.workflow_path
             and snapshot.get('ref') == cfg.default_ref and snapshot.get('event') == cfg.event
             and isinstance(sha, str) and re.fullmatch(r'[0-9a-f]{40}', sha))
    _require(isinstance(claims, dict)
             and claims.get('iss') == 'https://token.actions.githubusercontent.com'
             and claims.get('aud') == cfg.audience
             and claims.get('repository_id') == str(cfg.repository_id)
             and claims.get('run_id') == str(run_id)
             and claims.get('run_attempt') == str(attempt)
             and claims.get('workflow_ref') == cfg.workflow_ref
             and claims.get('ref') == cfg.default_ref and claims.get('ref_type') == 'branch'
             and claims.get('event_name') == cfg.event and claims.get('sha') == sha)
    _require(type(now) in (int, float) and type(claims.get('exp')) is int
             and type(claims.get('iat')) is int and claims['iat'] <= now < claims['exp']
             and (claims.get('nbf') is None or type(claims['nbf']) is int and claims['nbf'] <= now))
    workflow_sha = claims.get('workflow_sha')
    check_id = claims.get('check_run_id')
    _require(isinstance(workflow_sha, str) and re.fullmatch(r'[0-9a-f]{40}', workflow_sha)
             and isinstance(check_id, str) and re.fullmatch(r'[1-9][0-9]{0,19}', check_id))
    reusable_claims = ('job_workflow_ref' in claims, 'job_workflow_sha' in claims)
    _require(reusable_claims == (False, False)
             or (reusable_claims == (True, True)
                 and claims['job_workflow_ref'] == cfg.workflow_ref
                 and claims['job_workflow_sha'] == workflow_sha))


class GraphEvidence:
    """Check signed preflight identity and reviewed immutable workflow bytes.

    validate_token(token, issuer, audience) must verify a JWT against GitHub's
    trusted keys, allowed algorithms, issuer, audience and temporal claims. It
    must return verified claims or raise. list_jobs(run_id, attempt) must read
    every page from GitHub and return JobListing. read_workflow(path, sha) must
    fetch exact bytes at the commit from the configured repository. None may
    derive its trust anchors from the token or the triggering request.
    """
    def __init__(self, config, validate_token, list_jobs, read_workflow, clock=time.time):
        self.config = config
        self.validate_token = validate_token
        self.list_jobs = list_jobs
        self.read_workflow = read_workflow
        self.clock = clock

    def verify(self, token, snapshot):
        return self.verify_preflight_job(token, snapshot) is not None

    def verify_preflight_job(self, token, snapshot):
        """Return the independently listed API job ID, or None on denial."""
        try:
            return self._verify(token, snapshot)
        except Exception:
            return None

    def _verify_claims(self, token, snapshot):
        cfg = self.config
        _require(isinstance(cfg, GraphConfig) and _positive(cfg.repository_id)
                 and _positive(cfg.run_workflow_id)
                 and isinstance(cfg.workflow_path, str)
                 and re.fullmatch(r'\.github/workflows/[A-Za-z0-9_.-]+\.ya?ml', cfg.workflow_path)
                 and all(isinstance(v, str) and v for v in
                         (cfg.workflow_ref, cfg.default_ref, cfg.event, cfg.audience, cfg.preflight_job_name))
                 and cfg.default_ref.startswith('refs/heads/')
                 and re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/'
                                  + re.escape(cfg.workflow_path) + '@' + re.escape(cfg.default_ref),
                                  cfg.workflow_ref)
                 and cfg.event in ('push', 'workflow_run') and valid_job_names(cfg)
                 and isinstance(cfg.reviewed_sha256, tuple) and bool(cfg.reviewed_sha256)
                 and all(isinstance(v, str) and re.fullmatch(r'[0-9a-f]{64}', v)
                         for v in cfg.reviewed_sha256)
                 and len(set(cfg.reviewed_sha256)) == len(cfg.reviewed_sha256))
        _require(callable(self.validate_token) and callable(self.list_jobs) and callable(self.read_workflow)
                 and callable(self.clock) and isinstance(token, str) and 0 < len(token) <= 32768
                 and isinstance(snapshot, dict))
        claims = self.validate_token(token, 'https://token.actions.githubusercontent.com', cfg.audience)
        verify_claim_binding(cfg, claims, snapshot, self.clock())
        return claims

    def _verify(self, token, snapshot):
        claims = self._verify_claims(token, snapshot)
        cfg = self.config
        run_id, attempt, sha = (snapshot[key] for key in ('run_id', 'attempt', 'sha'))
        workflow_sha, check_id = (claims[key] for key in ('workflow_sha', 'check_run_id'))
        listing = self.list_jobs(run_id, attempt)
        verify_listing(cfg, listing, run_id, attempt, check_id, sha, require_all=False)
        contents = self.read_workflow(cfg.workflow_path, workflow_sha)
        _require(isinstance(contents, bytes) and 0 < len(contents) <= 1024 * 1024
                 and hashlib.sha256(contents).hexdigest() in cfg.reviewed_sha256)
        return next(job['id'] for job in listing.jobs if job['name'] == cfg.preflight_job_name)
