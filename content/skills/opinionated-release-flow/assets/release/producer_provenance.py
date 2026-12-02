"""Bridge a pinned GitHub artifact verifier to a distinct producer-job witness.

This read-only verifier requires independently configured pins, an independently
protected producer witness, complete successful job lookup and executed-graph
qualification. It does not provide a witness service, durable history, trusted
graph, release authorization or a publication fence. The shipped GitHub
artifact verifier supports a current PR only while it remains open; historical
candidate evidence requires a separately qualified retention authority.
"""
import base64
from dataclasses import asdict, dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import stat

import job_witness
import receipt
import stage_receipt_verifier


class ProducerDenied(Exception):
    pass


TYPE = 'repo-init.producer-job-witness.v1'


def _require(value):
    if not value:
        raise ProducerDenied('Producer provenance denied')


def _unique(pairs):
    result = {}
    for key, value in pairs:
        _require(key not in result)
        result[key] = value
    return result


def _json(data):
    _require(type(data) is bytes and 0 < len(data) <= 4 * 1024 * 1024)
    try:
        return json.loads(data.decode('utf-8'), object_pairs_hook=_unique,
                          parse_constant=lambda _: (_ for _ in ()).throw(ProducerDenied('Invalid JSON')))
    except Exception:
        raise ProducerDenied('Producer evidence is invalid') from None


def _hash(data):
    return hashlib.sha256(data).hexdigest()


def _sha(value):
    return type(value) is str and re.fullmatch(r'[0-9a-f]{64}', value) is not None


@dataclass(frozen=True)
class ProducerJob:
    """Independently pinned producer job; unlike stage it has no environment."""
    repository: str
    repository_id: int
    workflow_id: int
    workflow_ref: str
    workflow_sha: str
    ref: str
    sha: str
    event_name: str
    run_id: int
    run_attempt: int
    job_id: int
    check_run_id: int
    job_name: str


@dataclass(frozen=True)
class Policy:
    """These pins must be supplied by an independent trusted host."""
    expected_job: ProducerJob
    source_sha: str
    artifact_id: int
    archive_sha256: str
    bundle_path: str
    bundle_sha256: str
    attestation_digest: str
    signer_workflow: str
    signer_digest: str
    predicate_type: str
    verifier_path: str
    verifier_sha256: str
    gh_path: str
    gh_sha256: str
    witness_public_key: str
    witness_key_sha256: str


def _validate_policy(policy):
    _require(type(policy) is Policy and type(policy.expected_job) is ProducerJob)
    expected = policy.expected_job
    # Reuse the stage verifier's metadata checks only; the sentinel is never a
    # signed producer claim and does not add an environment to a build job.
    job_witness.ExpectedJob(**asdict(expected), environment='metadata-only')
    _require(expected.event_name in ('push', 'workflow_dispatch')
             and type(policy.artifact_id) is int and 0 < policy.artifact_id <= receipt.MAX_ID
             and all(_sha(value) for value in (policy.archive_sha256, policy.bundle_sha256,
                                               policy.verifier_sha256, policy.gh_sha256,
                                               policy.witness_key_sha256))
             and re.fullmatch(r'[0-9a-f]{40}', policy.source_sha or '')
             and re.fullmatch(r'[0-9a-f]{40}', policy.signer_digest or '')
             and type(policy.attestation_digest) is str
             and re.fullmatch(r'sha256:[0-9a-f]{64}', policy.attestation_digest)
             and receipt._bundle_path(policy.bundle_path)
             and type(policy.predicate_type) is str and 0 < len(policy.predicate_type) <= 2048
             and all(32 < ord(c) < 127 for c in policy.predicate_type)
             and type(policy.signer_workflow) is str
             and policy.signer_workflow.startswith(expected.repository + '/')
             and receipt._match(receipt._WORKFLOW, policy.signer_workflow[len(expected.repository) + 1:])
             and expected.workflow_ref == policy.signer_workflow + '@' + expected.ref
             and policy.signer_digest == expected.workflow_sha
             and all(type(p) is str and os.path.isabs(p) for p in
                     (policy.verifier_path, policy.gh_path, policy.witness_public_key)))


def _pins(policy, record):
    _validate_policy(policy)
    expected = policy.expected_job
    _require(policy.signer_workflow == expected.repository + '/' + record['producer_workflow'])
    comparisons = {'repository_id': expected.repository_id, 'producer_workflow_id': expected.workflow_id,
                   'producer_job_id': expected.job_id, 'producer_check_run_id': expected.check_run_id,
                   'producer_run_id': expected.run_id, 'producer_attempt': expected.run_attempt,
                   'producer_run_sha': expected.sha, 'producer_workflow_sha': expected.workflow_sha,
                   'source_sha': policy.source_sha, 'artifact_id': policy.artifact_id,
                   'archive_sha256': policy.archive_sha256, 'bundle_path': policy.bundle_path,
                   'bundle_sha256': policy.bundle_sha256, 'attestation_digest': policy.attestation_digest}
    _require(all(record[key] == value for key, value in comparisons.items()))


def _snapshot(path, expected_digest, destination, executable=False):
    try:
        source = Path(path).resolve(strict=True)
        info = source.stat()
        _require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= 150 * 1024 * 1024)
        digest = hashlib.sha256()
        with source.open('rb') as reader, open(destination, 'xb') as writer:
            remaining = info.st_size
            while remaining:
                data = reader.read(min(1024 * 1024, remaining))
                _require(data)
                digest.update(data)
                writer.write(data)
                remaining -= len(data)
            _require(not reader.read(1))
        _require(digest.hexdigest() == expected_digest)
        if executable:
            os.chmod(destination, 0o700)
    except ProducerDenied:
        raise
    except OSError:
        raise ProducerDenied('Pinned producer verifier unavailable') from None


def _verified_artifact(policy, record_bytes, identity_bytes, bundle):
    record = _json(record_bytes)
    identity = _json(identity_bytes)
    job = policy.expected_job
    expected = {'repository': job.repository, 'repository_id': str(job.repository_id),
                'producer_workflow_id': str(job.workflow_id), 'producer_run_id': str(job.run_id),
                'producer_attempt': str(job.run_attempt), 'source_sha': policy.source_sha,
                'artifact_id': str(policy.artifact_id), 'archive_sha256': 'sha256:' + policy.archive_sha256,
                'bundle_sha256': policy.bundle_sha256}
    _require(type(record) is dict and record == expected
             and type(identity) is dict and identity == {'scheme': 'dsse-cert-sha256-v1',
                                                         'digest': policy.attestation_digest}
             and type(bundle) is bytes and 0 < len(bundle) <= 64 * 1024 * 1024
             and _hash(bundle) == policy.bundle_sha256)
    return record


def evidence_digest(policy):
    """Digest immutable producer facts for a separate producer-job witness."""
    job = policy.expected_job
    value = {'type': 'repo-init.producer-evidence.v1', 'version': 1, 'identity': asdict(job),
             'source_sha': policy.source_sha, 'artifact_id': policy.artifact_id,
             'archive_sha256': policy.archive_sha256, 'bundle_path': policy.bundle_path,
             'bundle_sha256': policy.bundle_sha256, 'attestation_digest': policy.attestation_digest,
             'signer_workflow': policy.signer_workflow, 'signer_digest': policy.signer_digest,
             'predicate_type': policy.predicate_type}
    return 'sha256:' + _hash(job_witness._canonical(value))


def _verify_witness(policy, envelope, *, openssl):
    _require(type(envelope) is dict and set(envelope) == {'payload', 'signature'}
             and type(envelope['payload']) is dict)
    payload = envelope['payload']
    _require(set(payload) == {'type', 'version', 'evidence_digest', 'identity', 'nonce', 'issued_at'}
             and payload['type'] == TYPE and type(payload['version']) is int and payload['version'] == 1
             and payload['evidence_digest'] == evidence_digest(policy)
             and job_witness._canonical(payload['identity']) == job_witness._canonical(asdict(policy.expected_job))
             and type(payload['nonce']) is str and re.fullmatch(r'[0-9a-f]{64}', payload['nonce'])
             and type(payload['issued_at']) is int and payload['issued_at'] >= 0)
    encoded = envelope['signature']
    _require(type(encoded) is str and len(encoded) == 88)
    try:
        signature = base64.b64decode(encoded, validate=True)
        _require(len(signature) == 64 and base64.b64encode(signature).decode('ascii') == encoded)
        der = job_witness._pinned_public_der(openssl, policy.witness_public_key, policy.witness_key_sha256)
        job_witness._verify_signature(openssl, der, job_witness._canonical(payload), signature)
    except ProducerDenied:
        raise
    except Exception:
        raise ProducerDenied('Producer witness denied') from None


def verify_provenance(receipt_bytes, policy, witness_envelope, *, reader, credential,
                      verify_execution_graph, openssl='/usr/bin/openssl'):
    """Verify fresh artifact bytes and the producer job for one stage receipt.

    The host must independently pin ``policy`` and provide a separately
    protected producer-purpose witness whose signer checked OIDC identity and
    complete job graph before signing this evidence digest. A job signature
    alone does not prove that job issued the attestation or built its subject;
    the graph verifier independently binds the exact evidence to the issuance,
    checkout/build handoff and pinned job, excludes competing issuers, and
    verifies the build job has no environment or release-key access.
    The independently scoped reader fetches the exact latest successful
    completed attempt before and after bounded artifact verification. Its
    credential verifier, the graph control and their custody are not supplied
    by this module. The gh binary and its redirect handling remain trusted.

    Current verifier support is limited to push/dispatch branch jobs. It cannot
    reconstruct a candidate PR after merge; retained H evidence is a separate
    unimplemented authority. No publication or release authorization occurs.
    """
    failed = False
    try:
        # Local imports avoid a dependency cycle: the reader and shared byte
        # verifier depend on this module's policy and signature helpers.
        import github_attempt_reader
        import producer_in_progress
        _require(type(reader) is github_attempt_reader.GitHubAttemptReader
                 and type(credential) is github_attempt_reader.ReadCredential
                 and reader.matches_credential(credential) is True
                 and reader.state == 'completed_success'
                 and job_witness._canonical(asdict(reader.expected)) == job_witness._canonical(asdict(policy.expected_job))
                 and callable(verify_execution_graph))
        record = receipt.parse_receipt(receipt_bytes)
        _pins(policy, record)
        _verify_witness(policy, witness_envelope, openssl=openssl)

        def check_completed():
            observation = reader.lookup(policy.expected_job)
            metadata = job_witness.ExpectedJob(**asdict(policy.expected_job), environment='metadata-only')
            stage_receipt_verifier._completed_attempt(observation, metadata, record['producer_workflow'])
            _require(verify_execution_graph(policy, observation, evidence_digest(policy)) is True)

        check_completed()
        producer_in_progress._verify_artifact(policy, reader, credential)
        check_completed()
    except Exception:
        failed = True
    if failed:
        raise ProducerDenied('Producer provenance unavailable')
    return True
