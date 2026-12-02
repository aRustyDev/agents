"""Verify a stage receipt against a job-bound witness and completed attempt.

This unwired verifier is not a provisioned signing authority. Its expected job,
public key, GitHub reader and independent provenance/target controls must come
from reviewed host configuration, never receipt-selected trust anchors.
"""

import hashlib
import re

import job_witness
import receipt


class StageReceiptDenied(Exception):
    """A stage receipt or one of its required controls could not be verified."""


def _require(condition):
    if not condition:
        raise StageReceiptDenied('Stage receipt verification denied') from None


def _call_control(control, *args):
    # Discard callback exceptions and suppress ambient traceback context.
    try:
        return control(*args)
    except Exception:
        pass
    raise StageReceiptDenied('Stage receipt control unavailable') from None


def _completed_attempt(observation, expected, workflow_path):
    _require(isinstance(observation, job_witness.AttemptObservation)
             and isinstance(observation.run, dict))
    run, listing = observation.run, observation.listing
    repository, head_repository = run.get('repository'), run.get('head_repository')
    _require(type(run.get('id')) is int and run['id'] == expected.run_id
             and type(run.get('run_attempt')) is int and run['run_attempt'] == expected.run_attempt
             and type(run.get('workflow_id')) is int and run['workflow_id'] == expected.workflow_id
             and run.get('head_sha') == expected.sha and run.get('event') == expected.event_name
             and run.get('head_branch') == expected.ref[len('refs/heads/'):]
             and run.get('path') == workflow_path
             and run.get('status') == 'completed' and run.get('conclusion') == 'success'
             and isinstance(repository, dict) and type(repository.get('id')) is int
             and repository['id'] == expected.repository_id and repository.get('full_name') == expected.repository
             and isinstance(head_repository, dict) and type(head_repository.get('id')) is int
             and head_repository['id'] == expected.repository_id
             and head_repository.get('full_name') == expected.repository)
    _require(getattr(listing, 'complete', None) is True
             and type(getattr(listing, 'run_id', None)) is int and listing.run_id == expected.run_id
             and type(getattr(listing, 'attempt', None)) is int and listing.attempt == expected.run_attempt
             and type(getattr(listing, 'total_count', None)) is int
             and isinstance(getattr(listing, 'jobs', None), (tuple, list))
             and 1 <= listing.total_count <= 256 and listing.total_count == len(listing.jobs))
    prefix = 'https://api.github.com/repos/' + expected.repository + '/check-runs/'
    ids, urls, found = set(), set(), []
    for job in listing.jobs:
        _require(isinstance(job, dict) and type(job.get('id')) is int and 0 < job['id'] < 10 ** 20
                 and job['id'] not in ids and type(job.get('run_id')) is int
                 and job['run_id'] == expected.run_id and type(job.get('run_attempt')) is int
                 and job['run_attempt'] == expected.run_attempt and job.get('head_sha') == expected.sha
                 and isinstance(job.get('check_run_url'), str)
                 and re.fullmatch(re.escape(prefix) + r'[1-9][0-9]{0,19}', job['check_run_url']) is not None
                 and job['check_run_url'] not in urls)
        ids.add(job['id'])
        urls.add(job['check_run_url'])
        if job['id'] == expected.job_id:
            found.append(job)
    _require(len(found) == 1 and found[0]['check_run_url'] == prefix + str(expected.check_run_id)
             and found[0].get('name') == expected.job_name
             and found[0].get('status') == 'completed' and found[0].get('conclusion') == 'success')


def verify_stage_receipt(receipt_bytes, witness_envelope, expected, public_key, *,
                         key_sha256, lookup_completed_attempt, verify_provenance, verify_target,
                         openssl='/usr/bin/openssl'):
    """Verify the exact bytes, signed job identity and independently fetched job.

    ``expected`` is host-pinned: its repo, workflow, source, run, attempt and
    job identity must be established independently of this untrusted receipt.
    The lookup must fetch complete exact-attempt metadata and jobs freshly from
    GitHub, and the provenance/target callbacks must independently validate the
    same receipt bytes and return literal True. The target callback must verify
    the historical observation, not only read the current shared stage alias.
    ``key_sha256`` is the independently provisioned SHA-256 of the witness
    Ed25519 public key's SubjectPublicKeyInfo DER, not an input from the receipt.
    Callback trust, witness custody, job graph, request freshness, protection
    and authorization are separate activation prerequisites.
    """
    try:
        _require(isinstance(expected, job_witness.ExpectedJob)
                 and all(callable(value) for value in
                         (lookup_completed_attempt, verify_provenance, verify_target)))
        record = receipt.parse_receipt(receipt_bytes)
        workflow_path = record['stage_workflow']
        _require(record['repository_id'] == expected.repository_id
                 and record['base_ref'] == expected.ref
                 and expected.workflow_ref == expected.repository + '/' + workflow_path + '@' + expected.ref
                 and record['stage_workflow_id'] == expected.workflow_id
                 and record['stage_controller_sha'] == expected.sha
                 and record['stage_workflow_sha'] == expected.workflow_sha
                 and record['stage_run_id'] == expected.run_id
                 and record['stage_attempt'] == expected.run_attempt
                 and record['stage_job_id'] == expected.job_id
                 and record['stage_check_run_id'] == expected.check_run_id)
        digest = 'sha256:' + hashlib.sha256(receipt_bytes).hexdigest()
        _require(job_witness.verify_witness(witness_envelope, expected, digest, public_key,
                                            key_sha256=key_sha256, openssl=openssl) is True)
        observation = _call_control(lookup_completed_attempt, expected)
        _call_control(_completed_attempt, observation, expected, workflow_path)
        _require(_call_control(verify_provenance, receipt_bytes) is True
                 and _call_control(verify_target, receipt_bytes) is True)
        return True
    except StageReceiptDenied:
        raise
    except Exception as error:
        raise StageReceiptDenied('Stage receipt verification unavailable') from error
