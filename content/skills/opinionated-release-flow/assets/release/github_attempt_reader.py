"""Read a pinned GitHub.com workflow attempt and immutable workflow bytes.

This adapter supplies observations to stage and producer witness/verifier
callbacks. It is not an admission fence, trusted workflow-graph verifier, or
proof of signer custody. The host must independently authenticate the scoped
reader credential and accepted permissions and protect all pins.
"""
import base64
from dataclasses import asdict, dataclass, field
import hashlib
import json
import re
import time
from urllib import error, parse, request

import job_witness
import producer_provenance
import stage_receipt_verifier


class AttemptReadDenied(Exception):
    """The pinned GitHub observation is unavailable or inconsistent."""


@dataclass(frozen=True)
class ReadCredential:
    """Host-supplied claims; the independent verifier authenticates them."""
    token: str = field(repr=False)
    app_id: int
    installation_id: int
    expires_at: int


@dataclass(frozen=True)
class JobListing:
    run_id: int
    attempt: int
    total_count: int
    jobs: tuple
    complete: bool = True


class _NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _require(ok):
    if not ok:
        raise AttemptReadDenied('GitHub attempt read denied')


def _unique(pairs):
    value = {}
    for key, item in pairs:
        _require(key not in value)
        value[key] = item
    return value


def _canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False,
                      separators=(',', ':')).encode('ascii')


def _contains_secret(value, secret):
    if type(value) is str:
        return secret in value
    if type(value) is list:
        return any(_contains_secret(item, secret) for item in value)
    if type(value) is dict:
        return any(_contains_secret(key, secret) or _contains_secret(item, secret)
                   for key, item in value.items())
    return False


class GitHubAttemptReader:
    """Fixed-origin scoped reader for one independently pinned job identity.

    ``verify_credential(expected, credential)`` must independently authenticate
    the actual token, App and installation, repository-only scope, read-only
    grants, expiry and non-revocation. Repository enumeration alone cannot prove
    App identity or absence of write grants. The callback receives a secret and
    must not log, persist or disclose it; it is a host trust boundary.

    ``state`` is ``in_progress`` for a witness or ``completed_success`` for a
    completed-job verifier. ``lookup`` is compatible with their callbacks.
    ``transport`` is an injectable opener for isolated tests; its custody and
    TLS roots are trusted. The result does not verify the whole executed graph.
    """
    def __init__(self, expected, workflow_sha256, credential, *, verify_credential,
                 state, clock=lambda: int(time.time()), transport=None, max_jobs=256):
        failed = False
        try:
            _require(type(expected) in (job_witness.ExpectedJob, producer_provenance.ProducerJob)
                     and type(workflow_sha256) is str and re.fullmatch(r'[0-9a-f]{64}', workflow_sha256)
                     and type(credential) is ReadCredential and callable(verify_credential)
                     and callable(clock) and state in ('in_progress', 'completed_success')
                     and type(max_jobs) is int and 1 <= max_jobs <= 256)
            fields = asdict(expected)
            metadata = (expected if type(expected) is job_witness.ExpectedJob else
                        job_witness.ExpectedJob(**fields, environment='metadata-only'))
            owner, repo = metadata.repository.split('/')
            _require(all(re.fullmatch(r'[A-Za-z0-9_.-]+', value) and value not in ('.', '..')
                         for value in (owner, repo)))
            prefix = metadata.repository + '/'
            suffix = '@' + metadata.ref
            path = metadata.workflow_ref[len(prefix):-len(suffix)]
            _require(metadata.workflow_ref == prefix + path + suffix
                     and re.fullmatch(r'\.github/workflows/[A-Za-z0-9_.-]+\.ya?ml', path)
                     and type(credential.token) is str and 0 < len(credential.token) <= 4096
                     and all(32 < ord(c) < 127 for c in credential.token)
                     and type(credential.app_id) is int and credential.app_id > 0
                     and type(credential.installation_id) is int and credential.installation_id > 0
                     and type(credential.expires_at) is int and credential.expires_at > 0)
            self._expected, self._metadata = expected, metadata
            self._identity = _canonical(fields)
            self._credential, self._verify_credential = credential, verify_credential
            self._clock, self._state, self._max_jobs = clock, state, max_jobs
            self._workflow_sha256, self._workflow_path = workflow_sha256, path
            self._prefix = '/repos/' + owner + '/' + repo
            self._opener = transport if transport is not None else request.build_opener(
                request.ProxyHandler({}), _NoRedirect())
            _require(callable(getattr(self._opener, 'open', None)))
            self._credential_check()
        except Exception:
            failed = True
        if failed:
            raise AttemptReadDenied('GitHub reader configuration denied')

    @property
    def expected(self):
        return self._expected

    @property
    def state(self):
        return self._state

    def matches_credential(self, credential):
        """Bind a caller's credential object without returning its token."""
        return credential is self._credential

    def _credential_check(self):
        failed = False
        try:
            now = self._clock()
            _require(type(now) is int and 0 <= now < self._credential.expires_at
                     and self._verify_credential(self._expected, self._credential) is True)
        except Exception:
            failed = True
        if failed:
            raise AttemptReadDenied('GitHub reader credential denied')

    def _get(self, path, params=None):
        self._credential_check()
        _require(type(path) is str and path.startswith('/') and not path.startswith('//')
                 and '?' not in path and '#' not in path and '\\' not in path
                 and all(part not in ('.', '..') for part in path.split('/')))
        query = '' if params is None else '?' + parse.urlencode(params)
        req = request.Request('https://api.github.com' + path + query, headers={
            'Authorization': 'Bearer ' + self._credential.token,
            'Accept': 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28',
            'User-Agent': 'repo-init-attempt-reader'})
        try:
            with self._opener.open(req, timeout=10) as response:
                _require(response.status == 200)
                body = response.read(2 * 1024 * 1024 + 1)
            _require(type(body) is bytes and 0 < len(body) <= 2 * 1024 * 1024)
            value = json.loads(body.decode('utf-8'), object_pairs_hook=_unique,
                               parse_constant=lambda _: (_ for _ in ()).throw(AttemptReadDenied()))
            _require(not _contains_secret(value, self._credential.token))
            return value
        except Exception as exc:
            if isinstance(exc, error.HTTPError):
                try:
                    exc.close()
                except Exception:
                    pass
        raise AttemptReadDenied('GitHub attempt data unavailable')

    def _scope(self):
        scope = self._get('/installation/repositories', {'per_page': 100, 'page': 1})
        _require(type(scope) is dict and type(scope.get('total_count')) is int
                 and scope['total_count'] == 1 and type(scope.get('repositories')) is list
                 and len(scope['repositories']) == 1 and type(scope['repositories'][0]) is dict
                 and type(scope['repositories'][0].get('id')) is int
                 and scope['repositories'][0]['id'] == self._metadata.repository_id
                 and scope['repositories'][0].get('full_name') == self._metadata.repository)
        repository = self._get(self._prefix)
        _require(type(repository) is dict and type(repository.get('id')) is int
                 and repository['id'] == self._metadata.repository_id
                 and repository.get('full_name') == self._metadata.repository)

    def _run(self, exact):
        expected = self._metadata
        path = self._prefix + '/actions/runs/' + str(expected.run_id)
        if exact:
            path += '/attempts/' + str(expected.run_attempt)
        run = self._get(path)
        _require(type(run) is dict and type(run.get('id')) is int and run['id'] == expected.run_id
                 and type(run.get('run_attempt')) is int and run['run_attempt'] == expected.run_attempt)
        return run

    def _workflow(self):
        content = self._get(self._prefix + '/contents/' + self._workflow_path,
                            {'ref': self._metadata.workflow_sha})
        _require(type(content) is dict and content.get('type') == 'file'
                 and content.get('path') == self._workflow_path and content.get('encoding') == 'base64'
                 and type(content.get('size')) is int and 0 < content['size'] <= 1024 * 1024
                 and type(content.get('content')) is str)
        encoded = content['content'].replace('\n', '').replace('\r', '')
        _require(len(encoded) <= 4 * ((1024 * 1024 + 2) // 3))
        data = None
        try:
            data = base64.b64decode(encoded, validate=True)
        except Exception:
            pass
        if data is None:
            raise AttemptReadDenied('GitHub workflow bytes invalid')
        _require(len(data) == content['size'] and hashlib.sha256(data).hexdigest() == self._workflow_sha256)

    def _jobs(self):
        expected = self._metadata
        path = self._prefix + '/actions/runs/' + str(expected.run_id) + '/attempts/' + str(expected.run_attempt) + '/jobs'
        jobs, ids, total = [], set(), None
        for page in range(1, 5):
            data = self._get(path, {'per_page': 100, 'page': page})
            _require(type(data) is dict and type(data.get('total_count')) is int
                     and 1 <= data['total_count'] <= self._max_jobs
                     and (total is None or data['total_count'] == total)
                     and type(data.get('jobs')) is list and len(data['jobs']) <= 100)
            total = data['total_count']
            if len(jobs) == total:
                _require(not data['jobs'])
                return JobListing(expected.run_id, expected.run_attempt, total, tuple(jobs))
            for job in data['jobs']:
                _require(type(job) is dict and type(job.get('id')) is int and job['id'] > 0
                         and job['id'] not in ids and type(job.get('run_id')) is int
                         and job['run_id'] == expected.run_id and type(job.get('run_attempt')) is int
                         and job['run_attempt'] == expected.run_attempt)
                ids.add(job['id'])
                jobs.append(job)
            _require(len(jobs) <= total)
            if len(jobs) != total:
                _require(len(data['jobs']) == 100)
        raise AttemptReadDenied('GitHub jobs pagination incomplete')

    def lookup(self, expected):
        """Return a fresh independently fetched, state-checked observation."""
        try:
            _require(type(expected) is type(self._expected) and _canonical(asdict(expected)) == self._identity)
            self._scope()
            latest_first = self._run(False)  # Reject a superseded attempt before collection.
            first = self._run(True)
            self._workflow()
            listing = self._jobs()
            second = self._run(True)
            latest_second = self._run(False)  # Reject an attempt change during collection.
            self._scope()
            self._credential_check()
            observation = job_witness.AttemptObservation(second, listing)
            for run in (latest_first, first, second, latest_second):
                item = job_witness.AttemptObservation(run, listing)
                if self._state == 'in_progress':
                    job_witness._verify_attempt(item, self._metadata)
                else:
                    stage_receipt_verifier._completed_attempt(item, self._metadata, self._workflow_path)
            return observation
        except Exception:
            pass
        raise AttemptReadDenied('GitHub attempt observation denied')
