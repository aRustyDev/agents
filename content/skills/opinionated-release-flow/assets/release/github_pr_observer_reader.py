"""Scoped, read-only GitHub observations for a pinned PR observer job.

The host must independently authenticate the installation token, grants and
custody, plus the event and executed graph. Sampling cannot establish the
event-time head, prevent ABA or supply replay protection or an admission fence.
PR OIDC and REST metadata semantics require live qualification.
"""
import base64
from dataclasses import asdict, dataclass
import hashlib
import re
import time
from urllib import request

import github_attempt_reader as shared
import pr_job_identity as identity


class PRReadDenied(Exception):
    """A scoped PR observation or credential is unavailable."""


@dataclass(frozen=True)
class _Metadata:
    repository: str
    repository_id: int
    run_id: int
    run_attempt: int


def _require(value):
    if not value:
        raise PRReadDenied('PR observer read denied') from None


class GitHubPRObserverReader(shared.GitHubAttemptReader):
    """Fresh PR attempt and exact workflow bytes for ``identity.verify``.

    ``verify_credential`` must independently authenticate the actual token,
    App and installation, repository-only scope, read-only grants, expiry and
    non-revocation. It receives the actual PR pins and credential; it must not
    disclose or retain the secret. The pinned workflow source is not proof of
    the executed graph. ``transport`` is a trusted injectable test opener.
    """
    def __init__(self, expected, credential, *, verify_credential,
                 clock=lambda: int(time.time()), transport=None, max_jobs=256, state='in_progress'):
        try:
            identity._validate_expected(expected)
            _require(type(credential) is shared.ReadCredential and callable(verify_credential)
                     and callable(clock) and type(max_jobs) is int and 1 <= max_jobs <= 256
                     and state in ('in_progress', 'completed_success')
                     and type(credential.token) is str and 0 < len(credential.token) <= 4096
                     and all(32 < ord(c) < 127 for c in credential.token)
                     and all(type(getattr(credential, k)) is int and getattr(credential, k) > 0
                             for k in ('app_id', 'installation_id', 'expires_at')))
            self._caller_expected = expected
            self._expected = identity.ExpectedPRJob(**asdict(expected))
            self._identity = shared._canonical(asdict(expected))
            self._credential = credential
            self._credential_identity = shared._canonical(asdict(credential))
            self._verify_credential, self._clock, self._max_jobs = verify_credential, clock, max_jobs
            self._metadata = _Metadata(expected.repository, expected.repository_id, expected.run_id, expected.attempt)
            self._state = state
            self._prefix = '/repos/' + expected.repository
            self._settings = (self._prefix, max_jobs, self._state)
            self._opener = transport if transport is not None else request.build_opener(
                request.ProxyHandler({}), shared._NoRedirect())
            _require(callable(getattr(self._opener, 'open', None)))
            self._pinned_opener = self._opener
            self._pinned_credential_check = verify_credential
            self._pinned_clock = clock
            self._credential_check()
            return
        except Exception:
            pass
        raise PRReadDenied('PR reader configuration denied') from None

    def _unchanged(self):
        _require(shared._canonical(asdict(self._caller_expected)) == self._identity
                 and shared._canonical(asdict(self._expected)) == self._identity
                 and shared._canonical(asdict(self._credential)) == self._credential_identity
                 and type(self._metadata) is _Metadata
                 and shared._canonical(asdict(self._metadata)) == shared._canonical(asdict(
                     _Metadata(self._expected.repository, self._expected.repository_id,
                               self._expected.run_id, self._expected.attempt)))
                 and self._prefix == '/repos/' + self._expected.repository
                 and type(self._prefix) is str and type(self._max_jobs) is int and type(self._state) is str
                 and (self._prefix, self._max_jobs, self._state) == self._settings
                 and self._opener is self._pinned_opener
                 and self._verify_credential is self._pinned_credential_check
                 and self._clock is self._pinned_clock)

    def _credential_check(self):
        try:
            self._unchanged()
            now = self._clock()
            self._unchanged()
            _require(type(now) is int and 0 <= now < self._credential.expires_at
                     and self._verify_credential(self._expected, self._credential) is True)
            self._unchanged()
            return
        except Exception:
            pass
        raise PRReadDenied('PR reader credential denied') from None

    def _current_pr(self):
        e = self._expected
        pr = self._get(self._prefix + '/pulls/' + str(e.pull_request))
        _require(type(pr) is dict and type(pr.get('number')) is int and pr['number'] == e.pull_request
                 and pr.get('state') == 'open' and 'merged_at' in pr and pr['merged_at'] is None)
        for key, ref in (('base', e.base_ref), ('head', e.head_ref)):
            side = pr.get(key)
            _require(type(side) is dict and side.get('ref') == ref[len('refs/heads/'):]
                     and type(side.get('repo')) is dict and type(side['repo'].get('id')) is int
                     and side['repo']['id'] == e.repository_id and side['repo'].get('full_name') == e.repository)
        _require(pr['head'].get('sha') == e.head_sha)

    def _workflow_bytes(self):
        e = self._expected
        item = self._get(self._prefix + '/contents/' + e.workflow_path, {'ref': e.workflow_sha})
        _require(type(item) is dict and item.get('type') == 'file' and item.get('path') == e.workflow_path
                 and item.get('encoding') == 'base64' and type(item.get('size')) is int
                 and 0 < item['size'] <= 1024 * 1024 and type(item.get('content')) is str)
        encoded = item['content'].replace('\n', '').replace('\r', '')
        _require(len(encoded) <= 4 * ((1024 * 1024 + 2) // 3))
        data = base64.b64decode(encoded, validate=True)
        _require(len(data) == item['size'] and hashlib.sha256(data).hexdigest() == e.workflow_sha256)
        return data

    def lookup(self, expected):
        """Return fresh latest/exact run metadata and all exact-attempt jobs."""
        try:
            self._unchanged()
            _require(type(expected) is identity.ExpectedPRJob and shared._canonical(asdict(expected)) == self._identity)
            self._scope()
            latest_first, exact_first = self._run(False), self._run(True)
            self._current_pr()
            self._workflow_bytes()
            jobs = self._jobs()
            exact_second, latest_second = self._run(True), self._run(False)
            self._current_pr()
            self._scope()
            self._credential_check()
            for run in (latest_first, exact_first, exact_second, latest_second):
                identity._run(run, self._expected, state=self._state)
            identity._listing(jobs, self._expected, state=self._state)
            self._unchanged()
            return latest_second, exact_second, jobs
        except Exception:
            pass
        raise PRReadDenied('PR observer observation denied') from None

    def read_workflow(self, path, sha):
        """Read only the independently pinned path and revision, returning bytes."""
        try:
            self._unchanged()
            _require(type(path) is str and path == self._expected.workflow_path
                     and type(sha) is str and sha == self._expected.workflow_sha)
            self._scope()
            data = self._workflow_bytes()
            self._scope()
            self._credential_check()
            self._unchanged()
            return data
        except Exception:
            pass
        raise PRReadDenied('PR observer workflow unavailable') from None
