"""Read-only GitHub candidate checks; not an event-link authority.

An independently protected authority must authenticate the exact observer to
controller event-time linkage, H, executed graph and replay/freshness state.
GitHub nested PR heads can be current rather than event-time. Read brackets do
not provide atomic authorization, immutable history or custody.
"""
import base64
import copy
from dataclasses import asdict
import hashlib
import re

import github_attempt_reader
import job_witness
import producer_provenance as producer
import stage_receipt_verifier


class CandidateReadDenied(Exception):
    """Pinned candidate observations or event-link authority failed."""


def _require(value):
    if not value:
        raise CandidateReadDenied('Candidate association denied') from None


class GitHubCandidateAssociation:
    """Candidate callback using a scoped controller reader and event authority.

    The exact controller reader must independently authenticate its credential.
    The separately protected ``verify_event_link`` must authenticate the precise
    controller run/attempt to observer run/attempt, event-time H, workflow
    revision and executed observer graph, with freshness and replay exclusion.
    A separately qualified eligibility and authorization fence must cover PR
    authorship, review, opt-in and changes through the later writer operation.
    A signed upstream webhook, an OIDC audience, or a callback returning True
    alone cannot establish that association. No callback receives a token. The
    authority, transport and their custody require independent qualification.
    """
    def __init__(self, policy, reader, *, verify_event_link, max_jobs=256):
        try:
            producer._validate_policy(policy)
            _require(policy.expected_job.event_name == 'workflow_run'
                     and type(reader) is github_attempt_reader.GitHubAttemptReader
                     and job_witness._canonical(asdict(reader.expected)) == job_witness._canonical(asdict(policy.expected_job))
                     and callable(verify_event_link) and type(max_jobs) is int and 1 <= max_jobs <= 256)
            self._policy, self._reader, self._verify_link, self._max_jobs = policy, reader, verify_event_link, max_jobs
            self._identity = job_witness._canonical(asdict(policy))
            self._prefix = '/repos/' + policy.expected_job.repository
            self._candidate = policy.candidate
            return
        except Exception:
            pass
        raise CandidateReadDenied('Candidate reader configuration denied') from None

    def _run(self, exact):
        c = self._candidate
        path = self._prefix + '/actions/runs/' + str(c.observer_run_id)
        if exact:
            path += '/attempts/' + str(c.observer_attempt)
        run = self._reader._get(path)
        repo = self._policy.expected_job.repository
        _require(type(run) is dict and type(run.get('id')) is int and run['id'] == c.observer_run_id
                 and type(run.get('run_attempt')) is int and run['run_attempt'] == c.observer_attempt
                 and type(run.get('workflow_id')) is int and run['workflow_id'] == c.observer_workflow_id
                 and run.get('path') == c.observer_workflow and run.get('event') == c.observer_event
                 and run.get('head_sha') == c.final_head_sha and run.get('head_branch') == c.head_ref[len('refs/heads/'):]
                 and run.get('status') == 'completed' and run.get('conclusion') == 'success')
        for key in ('repository', 'head_repository'):
            item = run.get(key)
            _require(type(item) is dict and type(item.get('id')) is int
                     and item['id'] == c.repository_id and item.get('full_name') == repo)
        associations = run.get('pull_requests')
        _require(type(associations) is list and len(associations) == 1 and type(associations[0]) is dict)
        pr = associations[0]
        _require(type(pr.get('number')) is int and pr['number'] == c.pull_request
                 and pr.get('url') == 'https://api.github.com' + self._prefix + '/pulls/' + str(c.pull_request))
        for key, ref in (('base', c.base_ref), ('head', c.head_ref)):
            item = pr.get(key)
            _require(type(item) is dict and item.get('ref') == ref[len('refs/heads/'):]
                     and type(item.get('repo')) is dict and type(item['repo'].get('id')) is int
                     and item['repo']['id'] == c.repository_id)
        # Deliberately never treat the nested PR head SHA as event-time identity.
        return run

    def _pr(self):
        c, name = self._candidate, self._policy.expected_job.repository
        pr = self._reader._get(self._prefix + '/pulls/' + str(c.pull_request))
        _require(type(pr) is dict and type(pr.get('number')) is int and pr['number'] == c.pull_request
                 and pr.get('state') == 'open' and 'merged_at' in pr and pr['merged_at'] is None)
        for key, ref in (('base', c.base_ref), ('head', c.head_ref)):
            side = pr.get(key)
            _require(type(side) is dict and side.get('ref') == ref[len('refs/heads/'):]
                     and type(side.get('repo')) is dict and type(side['repo'].get('id')) is int
                     and side['repo']['id'] == c.repository_id and side['repo'].get('full_name') == name)
        _require(pr['head'].get('sha') == c.final_head_sha)
        return pr

    def _workflow(self):
        c = self._candidate
        item = self._reader._get(self._prefix + '/contents/' + c.observer_workflow,
                                 {'ref': c.observer_workflow_sha})
        _require(type(item) is dict and item.get('type') == 'file' and item.get('path') == c.observer_workflow
                 and item.get('encoding') == 'base64' and type(item.get('size')) is int
                 and 0 < item['size'] <= 1024 * 1024 and type(item.get('content')) is str)
        encoded = item['content'].replace('\n', '').replace('\r', '')
        _require(len(encoded) <= 4 * ((1024 * 1024 + 2) // 3))
        data = base64.b64decode(encoded, validate=True)
        _require(len(data) == item['size'] and hashlib.sha256(data).hexdigest() == c.observer_workflow_sha256)

    def _jobs(self):
        c = self._candidate
        path = self._prefix + '/actions/runs/' + str(c.observer_run_id) + '/attempts/' + str(c.observer_attempt) + '/jobs'
        jobs, ids, urls, total = [], set(), set(), None
        prefix = 'https://api.github.com' + self._prefix + '/check-runs/'
        for page in range(1, 5):
            value = self._reader._get(path, {'per_page': 100, 'page': page})
            _require(type(value) is dict and type(value.get('total_count')) is int
                     and 1 <= value['total_count'] <= self._max_jobs
                     and (total is None or value['total_count'] == total)
                     and type(value.get('jobs')) is list and len(value['jobs']) <= 100)
            total = value['total_count']
            if len(jobs) == total:
                _require(not value['jobs'])
                found = [j for j in jobs if j['id'] == c.observer_job_id]
                _require(len(found) == 1 and found[0]['check_run_url'] == prefix + str(c.observer_check_run_id)
                         and found[0].get('name') == c.observer_job_name
                         and found[0].get('status') == 'completed' and found[0].get('conclusion') == 'success')
                return tuple(jobs)
            for j in value['jobs']:
                _require(type(j) is dict and type(j.get('id')) is int and 0 < j['id'] < 10 ** 20
                         and j['id'] not in ids and type(j.get('run_id')) is int and j['run_id'] == c.observer_run_id
                         and type(j.get('run_attempt')) is int and j['run_attempt'] == c.observer_attempt
                         and j.get('head_sha') == c.final_head_sha and type(j.get('check_run_url')) is str
                         and re.fullmatch(re.escape(prefix) + r'[1-9][0-9]{0,19}', j['check_run_url'])
                         and j['check_run_url'] not in urls)
                ids.add(j['id']); urls.add(j['check_run_url']); jobs.append(j)
            _require(len(jobs) <= total and (len(jobs) == total or len(value['jobs']) == 100))
        raise CandidateReadDenied('Candidate jobs pagination incomplete') from None

    def __call__(self, policy, observation, evidence_digest):
        try:
            _require(type(policy) is producer.Policy and job_witness._canonical(asdict(policy)) == self._identity
                     and evidence_digest == producer.evidence_digest(policy))
            metadata = job_witness.ExpectedJob(**asdict(policy.expected_job), environment='metadata-only')
            if self._reader.state == 'in_progress':
                job_witness._verify_attempt(observation, metadata)
            else:
                path = metadata.workflow_ref[len(metadata.repository) + 1:-(len(metadata.ref) + 1)]
                stage_receipt_verifier._completed_attempt(observation, metadata, path)
            self._reader._scope()
            controller_first = self._reader.lookup(policy.expected_job)
            first_latest, first = self._run(False), self._run(True)
            pr_first = self._pr()
            self._workflow()
            jobs = self._jobs()
            second = self._run(True)
            second_latest, pr_second = self._run(False), self._pr()
            controller_second = self._reader.lookup(policy.expected_job)
            self._reader._scope()
            _require(self._verify_link(policy, copy.deepcopy(controller_first), copy.deepcopy(controller_second),
                                       copy.deepcopy((first_latest, first, second, second_latest)),
                                       copy.deepcopy((pr_first, pr_second)), copy.deepcopy(jobs), evidence_digest) is True)
            # Link verification can include network and durable-history reads.
            # Recheck sampled eligibility after it returns; this is not an
            # atomic authorization or an ABA-resistant writer fence.
            _require(job_witness._canonical(asdict(policy)) == self._identity
                     and evidence_digest == producer.evidence_digest(policy))
            self._reader.lookup(policy.expected_job)
            self._run(False)
            self._run(True)
            self._pr()
            self._workflow()
            self._jobs()
            self._reader._scope()
            _require(job_witness._canonical(asdict(policy)) == self._identity
                     and evidence_digest == producer.evidence_digest(policy))
            return True
        except Exception:
            pass
        raise CandidateReadDenied('Candidate association unavailable') from None
