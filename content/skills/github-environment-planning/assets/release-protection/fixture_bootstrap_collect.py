"""Collect limited, read-only evidence for the disposable issue 868 fixture.

Pins must come from independent review, not from this collector's API responses.
No raw job logs are printed or saved. A marker is an observation, not proof of
secret provenance or deployment approval.
"""
import argparse
import base64
import hashlib
import json
import re
import subprocess
import sys

ORIGIN = 'https://api.github.com'
PREFIX = '/repos/aRustyDev/issue-868-disposable-bootstrap'
REPO_ID = 1483001534
WORKFLOW_ID = 440454530
PATH = '.github/workflows/issue-868-bootstrap.yml'
MARKER = 'issue-868-bootstrap-canary-present'
NAMES = ('Bootstrap preflight', 'Release canary')


class EvidenceError(Exception):
    pass


def get(path):
    # Paths are constructed locally from validated integers and pins, never from API URLs.
    try:
        result = subprocess.run(['gh', 'api', '--method', 'GET', ORIGIN + PREFIX + path],
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False, timeout=30)
    except subprocess.TimeoutExpired as exc:
        raise EvidenceError('GitHub GET timed out') from exc
    if result.returncode:
        raise EvidenceError('GitHub GET unavailable')
    return result.stdout


def read_json(path):
    try:
        return json.loads(get(path))
    except (ValueError, UnicodeError) as exc:
        raise EvidenceError('Invalid GitHub response') from exc


def marker_seen(log):
    # GitHub prefixes each output line with an ISO timestamp. The line must be
    # exactly the emitted marker, not the echoed shell command or a substring.
    return any(re.fullmatch(rb'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z ' + MARKER.encode(),
                            line) for line in log.splitlines())


def collect(run_id, attempt, sha, digest):
    if (type(run_id) is not int or run_id < 1 or type(attempt) is not int or attempt < 1
            or not re.fullmatch(r'[0-9a-f]{40}', sha)
            or not re.fullmatch(r'[0-9a-f]{64}', digest)):
        raise EvidenceError('Invalid independent pins or run/attempt')
    run = read_json(f'/actions/runs/{run_id}/attempts/{attempt}')
    if (run.get('id') != run_id or run.get('run_attempt') != attempt
            or run.get('workflow_id') != WORKFLOW_ID or run.get('path') != PATH
            or run.get('head_sha') != sha or run.get('head_branch') != 'main'
            or run.get('event') != 'push' or run.get('repository', {}).get('id') != REPO_ID
            or run.get('head_repository', {}).get('id') != REPO_ID
            or type(run.get('check_suite_id')) is not int or run['check_suite_id'] < 1):
        raise EvidenceError('Run identity or commit pin mismatch')
    content = read_json(f'/contents/{PATH}?ref={sha}')
    try:
        if content.get('encoding') != 'base64':
            raise ValueError('Unexpected encoding')
        data = base64.b64decode(''.join(content['content'].split()), validate=True)
    except (KeyError, TypeError, ValueError) as exc:
        raise EvidenceError('Workflow bytes unavailable') from exc
    if hashlib.sha256(data).hexdigest() != digest:
        raise EvidenceError('Workflow digest mismatch')
    response = read_json(f'/actions/runs/{run_id}/attempts/{attempt}/jobs?per_page=100')
    jobs = response.get('jobs')
    if not isinstance(jobs, list) or type(response.get('total_count')) is not int or response['total_count'] != len(jobs):
        raise EvidenceError('Incomplete job set')
    if any(not isinstance(j, dict) or j.get('name') not in NAMES for j in jobs):
        raise EvidenceError('Unexpected job')
    names = [j['name'] for j in jobs]
    if len(set(names)) != len(names):
        raise EvidenceError('Duplicate job')
    observations = []
    for name in NAMES:
        job = next((j for j in jobs if j['name'] == name), None)
        if job is None:
            observations.append({'name': name, 'observation': 'absent_from_attempt_listing'})
            continue
        job_id = job.get('id')
        if (type(job_id) is not int or job_id < 1 or job.get('run_id') != run_id
                or job.get('run_attempt') != attempt or job.get('head_sha') != sha):
            raise EvidenceError('Job identity mismatch')
        url = job.get('check_run_url')
        match = re.fullmatch(re.escape(ORIGIN + PREFIX + '/check-runs/') + r'([1-9][0-9]*)', url) if isinstance(url, str) else None
        if not match:
            raise EvidenceError('Unexpected check-run URL')
        check_id = int(match.group(1))
        check = read_json(f'/check-runs/{check_id}')
        if (check.get('id') != check_id or check.get('head_sha') != sha
                or check.get('check_suite', {}).get('id') != run.get('check_suite_id')):
            raise EvidenceError('Check-run identity mismatch')
        observation = {'name': name, 'job_id': job_id, 'check_run_id': check['id'],
                       'status': job.get('status'), 'conclusion': job.get('conclusion'),
                       'runner_id': job.get('runner_id')}
        if name == 'Release canary':
            steps = job.get('steps')
            marker_steps = [s for s in steps if isinstance(s, dict) and s.get('name') == 'Verify disposable marker'] if isinstance(steps, list) else []
            marker_step = marker_steps[0] if len(marker_steps) == 1 else None
            observation['marker_step'] = ({'status': marker_step.get('status'), 'conclusion': marker_step.get('conclusion')}
                                          if marker_step is not None else None)
            observation['marker'] = 'inconclusive'
            if (job.get('status') == 'completed' and job.get('conclusion') == 'skipped'
                    and 'runner_id' in job and 'runner_name' in job
                    and job['runner_id'] is None and job['runner_name'] is None
                    and job.get('steps') == []):
                observation['marker'] = 'observed_skipped_without_runner'
            elif marker_step and marker_step.get('status') == 'completed' and marker_step.get('conclusion') == 'success':
                try:
                    if marker_seen(get(f'/actions/jobs/{job_id}/logs')):
                        observation['marker'] = 'observed_exact_marker'
                except EvidenceError:
                    pass
        observations.append(observation)
    return {'schema': 'issue-868-bootstrap-observation/v1', 'repository_id': REPO_ID,
            'workflow_id': WORKFLOW_ID, 'workflow_path': PATH, 'environment': 'release',
            'run_id': run_id, 'attempt': attempt, 'head_sha': sha, 'workflow_sha256': digest,
            'check_suite_id': run.get('check_suite_id'), 'jobs': observations}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-id', required=True, type=int)
    parser.add_argument('--attempt', required=True, type=int)
    parser.add_argument('--head-sha', required=True, help='independently reviewed 40-character commit pin')
    parser.add_argument('--workflow-sha256', required=True, help='independently reviewed workflow digest')
    args = parser.parse_args()
    try:
        print(json.dumps(collect(args.run_id, args.attempt, args.head_sha, args.workflow_sha256), sort_keys=True))
    except (EvidenceError, OSError, TypeError) as exc:
        print(f'Evidence unavailable: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
