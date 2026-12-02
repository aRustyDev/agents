"""PR observer identity checks; not an event-link or replay authority.

This checker expects separately host-pinned PR-shaped OIDC merge ref/SHA and
REST run/job head SHA. These distinct values must never be inferred from each
other. Actual GitHub OIDC claim semantics, credential scope and graph/event
verification have not been live-qualified and must be established separately.
"""
from dataclasses import asdict, dataclass
import hashlib
import re
import time

import job_witness
import receipt


PREFIX = 'urn:repo-init:pr-observer:v1:'


class PRIdentityDenied(Exception):
    """The exact PR job identity or an independent control was unavailable."""


@dataclass(frozen=True)
class ExpectedPRJob:
    """All values are independently pinned by the host, never by the requester."""
    repository: str
    repository_id: int
    pull_request: int
    base_ref: str
    head_ref: str
    head_sha: str
    merge_sha: str
    oidc_base_ref: str
    oidc_head_ref: str
    workflow_id: int
    workflow_path: str
    workflow_ref: str
    workflow_sha: str
    workflow_sha256: str
    run_id: int
    attempt: int
    job_id: int
    check_run_id: int
    job_name: str
    binding_digest: str


def _require(value):
    if not value:
        raise PRIdentityDenied('PR observer identity denied') from None


def audience(binding_digest, nonce):
    _require(type(binding_digest) is str and re.fullmatch(r'sha256:[0-9a-f]{64}', binding_digest)
             and type(nonce) is str and re.fullmatch(r'[0-9a-f]{64}', nonce))
    return PREFIX + binding_digest[7:] + ':' + nonce


def _validate_expected(e):
    _require(type(e) is ExpectedPRJob
             and type(e.repository) is str and re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', e.repository)
             and all(part not in ('.', '..') for part in e.repository.split('/'))
             and all(type(getattr(e, k)) is int and 0 < getattr(e, k) <= receipt.MAX_ID for k in
                     ('repository_id', 'pull_request', 'workflow_id', 'run_id', 'attempt', 'job_id', 'check_run_id'))
             and receipt._git_ref(e.base_ref) and receipt._git_ref(e.head_ref) and e.base_ref != e.head_ref
             and all(type(getattr(e, k)) is str and receipt._match(receipt._HEX40, getattr(e, k))
                     for k in ('head_sha', 'merge_sha', 'workflow_sha'))
             and e.head_sha != e.merge_sha and type(e.workflow_sha256) is str
             and re.fullmatch(r'[0-9a-f]{64}', e.workflow_sha256)
             and all(type(getattr(e, k)) is str and 0 < len(getattr(e, k)) <= 255
                     and all(32 < ord(ch) < 127 for ch in getattr(e, k))
                     for k in ('oidc_base_ref', 'oidc_head_ref'))
             and receipt._match(receipt._WORKFLOW, e.workflow_path)
             and type(e.workflow_ref) is str and len(e.workflow_ref) <= 512
             and e.workflow_ref.startswith(e.repository + '/' + e.workflow_path + '@')
             and type(e.job_name) is str and 0 < len(e.job_name) <= 200
             and type(e.binding_digest) is str and re.fullmatch(r'sha256:[0-9a-f]{64}', e.binding_digest))
    suffix = e.workflow_ref[len(e.repository + '/' + e.workflow_path + '@'):]
    _require(suffix == 'refs/pull/' + str(e.pull_request) + '/merge' or receipt._git_ref(suffix))


def _claims(claims, expected, aud, now):
    e = expected
    required = {'iss': job_witness.ISSUER, 'aud': aud, 'repository': e.repository,
                'repository_id': str(e.repository_id), 'workflow_ref': e.workflow_ref,
                'workflow_sha': e.workflow_sha, 'ref': 'refs/pull/' + str(e.pull_request) + '/merge',
                'base_ref': e.oidc_base_ref, 'head_ref': e.oidc_head_ref,
                'sha': e.merge_sha, 'event_name': 'pull_request', 'run_id': str(e.run_id),
                'run_attempt': str(e.attempt), 'check_run_id': str(e.check_run_id)}
    _require(type(claims) is dict and 'environment' not in claims
             and all(type(claims.get(k)) is str and claims[k] == v for k, v in required.items())
             and all(type(claims.get(k)) is int for k in ('iat', 'nbf', 'exp'))
             and claims['iat'] <= now and claims['nbf'] <= now < claims['exp']
             and claims['iat'] < claims['exp'] and claims['nbf'] <= claims['exp']
             and claims['exp'] - claims['iat'] <= 600)


def _run(run, e, *, state='in_progress'):
    _require(state in ('in_progress', 'completed_success'))
    _require(type(run) is dict and type(run.get('id')) is int and run['id'] == e.run_id
             and type(run.get('run_attempt')) is int and run['run_attempt'] == e.attempt
             and type(run.get('workflow_id')) is int and run['workflow_id'] == e.workflow_id
             and run.get('event') == 'pull_request' and run.get('head_sha') == e.head_sha
             and run.get('head_branch') == e.head_ref[len('refs/heads/'):]
             and run.get('path') == e.workflow_path
             and ((state == 'in_progress' and run.get('status') == 'in_progress'
                   and 'conclusion' in run and run['conclusion'] is None)
                  or (state == 'completed_success' and run.get('status') == 'completed'
                      and run.get('conclusion') == 'success')))
    for key in ('repository', 'head_repository'):
        value = run.get(key)
        _require(type(value) is dict and type(value.get('id')) is int
                 and value['id'] == e.repository_id and value.get('full_name') == e.repository)
    prs = run.get('pull_requests')
    _require(type(prs) is list and len(prs) == 1 and type(prs[0]) is dict
             and type(prs[0].get('number')) is int and prs[0]['number'] == e.pull_request)
    for key, ref in (('base', e.base_ref), ('head', e.head_ref)):
        side = prs[0].get(key)
        _require(type(side) is dict and side.get('ref') == ref[len('refs/heads/'):]
                 and type(side.get('repo')) is dict and type(side['repo'].get('id')) is int
                 and side['repo']['id'] == e.repository_id)
    # Nested PR SHA can reflect current state; event-time H requires the
    # separate protected graph/event control and is not derived here.


def _listing(listing, e, *, state='in_progress'):
    _require(state in ('in_progress', 'completed_success'))
    _require(getattr(listing, 'complete', None) is True
             and type(getattr(listing, 'run_id', None)) is int and listing.run_id == e.run_id
             and type(getattr(listing, 'attempt', None)) is int and listing.attempt == e.attempt
             and type(getattr(listing, 'total_count', None)) is int
             and type(getattr(listing, 'jobs', None)) in (tuple, list)
             and 1 <= listing.total_count <= 256 and listing.total_count == len(listing.jobs))
    prefix = 'https://api.github.com/repos/' + e.repository + '/check-runs/'
    ids, urls, matches = set(), set(), []
    for job in listing.jobs:
        _require(type(job) is dict and type(job.get('id')) is int and 0 < job['id'] <= receipt.MAX_ID
                 and job['id'] not in ids and type(job.get('run_id')) is int and job['run_id'] == e.run_id
                 and type(job.get('run_attempt')) is int and job['run_attempt'] == e.attempt
                 and job.get('head_sha') == e.head_sha and type(job.get('check_run_url')) is str
                 and re.fullmatch(re.escape(prefix) + r'[1-9][0-9]{0,19}', job['check_run_url'])
                 and job['check_run_url'] not in urls
                 and (state != 'completed_success'
                      or (job.get('status') == 'completed' and job.get('conclusion') == 'success')))
        ids.add(job['id']); urls.add(job['check_run_url'])
        if job['id'] == e.job_id:
            matches.append(job)
    _require(len(matches) == 1 and matches[0]['check_run_url'] == prefix + str(e.check_run_id)
             and matches[0].get('name') == e.job_name
             and ((state == 'in_progress' and matches[0].get('status') == 'in_progress'
                   and 'conclusion' in matches[0] and matches[0]['conclusion'] is None)
                  or (state == 'completed_success' and matches[0].get('status') == 'completed'
                      and matches[0].get('conclusion') == 'success')))


def verify(token, expected, nonce, *, validator_factory, lookup, read_workflow,
           verify_event_graph, clock=lambda: int(time.time())):
    """Check a PR-shaped OIDC job against fresh independently fetched records.

    The validator must verify GitHub's signature, issuer, exact audience and
    times. ``lookup(expected)`` must fetch latest and exact attempt metadata
    and all job pages independently, returning ``(latest, exact, listing)``;
    ``read_workflow(path, sha)`` must fetch exact trusted repository bytes.
    ``verify_event_graph`` must independently authenticate the event-time PR
    projection, the executed graph and that only trusted steps could request
    the audience. It must also verify current PR eligibility and no release-key
    access. A True callback is not proof of that authority. The host must own
    and atomically consume a non-reusable nonce, protect signer/storage and
    separately bind this observer to a controller attempt; none is supplied
    here. Fresh sampled reads do not prevent ABA or authorize any writes.
    """
    try:
        _validate_expected(expected)
        original = job_witness._canonical(asdict(expected))
        pinned = ExpectedPRJob(**asdict(expected))
        def unchanged():
            _require(job_witness._canonical(asdict(expected)) == original
                     and job_witness._canonical(asdict(pinned)) == original)
        _require(type(token) is str and 0 < len(token) <= 32768
                 and all(callable(v) for v in (validator_factory, lookup, read_workflow, verify_event_graph, clock)))
        aud = audience(pinned.binding_digest, nonce)
        now = clock()
        unchanged()
        _require(type(now) is int and now >= 0)
        validator = validator_factory(aud)
        unchanged()
        _require(callable(validator))
        claims = validator(token, job_witness.ISSUER, aud)
        unchanged()
        _claims(claims, pinned, aud, now)
        for _ in range(2):
            observation = lookup(pinned)
            unchanged()
            _require(type(observation) is tuple and len(observation) == 3)
            latest, exact, listing = observation
            _run(latest, pinned); _run(exact, pinned); _listing(listing, pinned)
            workflow = read_workflow(pinned.workflow_path, pinned.workflow_sha)
            unchanged()
            _require(type(workflow) is bytes and 0 < len(workflow) <= 1024 * 1024
                     and hashlib.sha256(workflow).hexdigest() == pinned.workflow_sha256)
            _require(verify_event_graph(pinned, observation, pinned.binding_digest) is True)
            unchanged()
        settled = clock()
        unchanged()
        _require(type(settled) is int and settled >= now)
        _claims(claims, pinned, aud, settled)
        return True
    except Exception:
        pass
    raise PRIdentityDenied('PR observer identity unavailable') from None
