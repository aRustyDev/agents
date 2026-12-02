"""Read-only artifact observation while an exact producer job is running.

This is not release authorization or proof of eventual job success. The host
must separately qualify the reader, graph, build-to-attestation handoff,
nonce/signer custody, and retained H history. #868's completed-run verifier
remains unchanged and must still run after the job completes.
"""
from dataclasses import asdict
import hashlib
import io
import json
import os
from pathlib import Path
import selectors
import subprocess
import tempfile
import time
import types
import zipfile

import github_attempt_reader
import job_witness
import producer_provenance as provenance

MAX_METADATA = 2 * 1024 * 1024
MAX_ARCHIVE = 64 * 1024 * 1024
MAX_BUNDLE = 64 * 1024 * 1024
MAX_VERIFIED = 8 * 1024 * 1024
MAX_ENTRIES = 2000


class InProgressDenied(Exception):
    pass


def _require(value):
    if not value:
        raise InProgressDenied('In-progress producer evidence denied')


def _unique(pairs):
    result = {}
    for key, value in pairs:
        _require(key not in result)
        result[key] = value
    return result


def _json(data, maximum):
    _require(type(data) is bytes and 0 < len(data) <= maximum)
    try:
        return json.loads(data.decode('utf-8'), object_pairs_hook=_unique,
                          parse_constant=lambda _: (_ for _ in ()).throw(InProgressDenied('Invalid JSON')))
    except Exception:
        raise InProgressDenied('Invalid producer evidence') from None


def _run_bounded(argv, env, cwd, limit, timeout):
    """Capture bounded stdout; terminate timed-out or oversized CLI processes."""
    process = None
    try:
        process = subprocess.Popen(argv, env=env, cwd=cwd, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        deadline, output = time.monotonic() + timeout, bytearray()
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            while selector.get_map():
                remaining = deadline - time.monotonic()
                _require(remaining > 0)
                events = selector.select(remaining)
                _require(bool(events))
                for key, _ in events:
                    chunk = os.read(key.fileobj.fileno(), min(65536, limit + 1 - len(output)))
                    if not chunk:
                        selector.unregister(key.fileobj)
                    else:
                        output.extend(chunk)
                        _require(len(output) <= limit)
        remaining = deadline - time.monotonic()
        _require(remaining > 0 and process.wait(timeout=remaining) == 0 and output)
        return bytes(output)
    except Exception:
        if process is not None and process.poll() is None:
            process.kill()
            process.wait()
        raise InProgressDenied('GitHub producer read or verification failed') from None
    finally:
        if process is not None and process.stdout is not None:
            process.stdout.close()


def _bundle(archive, path):
    _require(type(archive) is bytes and 0 < len(archive) <= MAX_ARCHIVE)
    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as package:
            entries = package.infolist()
            _require(0 < len(entries) <= MAX_ENTRIES)
            names = [item.filename for item in entries]
            _require(len(names) == len(set(names)))
            matches = [item for item in entries if item.filename == path]
            _require(len(matches) == 1)
            item = matches[0]
            _require(not item.is_dir() and not (item.flag_bits & 1)
                     and item.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                     and 0 < item.file_size <= MAX_BUNDLE and 0 <= item.compress_size <= MAX_ARCHIVE)
            with package.open(item, 'r') as stream:
                body = stream.read(MAX_BUNDLE + 1)
            _require(len(body) == item.file_size and len(body) <= MAX_BUNDLE)
            return body
    except Exception:
        raise InProgressDenied('Invalid producer artifact archive') from None


def _helper(snapshot):
    """Load the independently reviewed, hash-pinned #868 verifier snapshot."""
    try:
        raw = Path(snapshot).read_bytes()
        _require(0 < len(raw) <= 1024 * 1024)
        module = types.ModuleType('_reviewed_repo_init_artifact_verifier')
        module.__file__ = snapshot
        exec(compile(raw, snapshot, 'exec'), module.__dict__)
        _require(callable(getattr(module, 'attestation_identity', None))
                 and callable(getattr(module, 'require_safe_gh_version', None)))
        return module
    except Exception:
        raise InProgressDenied('Pinned artifact verifier unavailable') from None


def _verified_attestation(policy, bundle, raw, helper):
    entries = _json(raw, MAX_VERIFIED)
    _require(type(entries) is list and 0 < len(entries) <= 100)
    job = policy.expected_job
    expected = {'repository': job.repository, 'repository_id': str(job.repository_id),
                'producer_workflow_id': str(job.workflow_id), 'producer_run_id': str(job.run_id),
                'producer_attempt': str(job.run_attempt), 'source_sha': policy.source_sha,
                'artifact_id': str(policy.artifact_id), 'archive_sha256': 'sha256:' + policy.archive_sha256}
    digest, matches = hashlib.sha256(bundle).hexdigest(), []
    for entry in entries:
        if type(entry) is not dict:
            continue
        verified = entry.get('verificationResult')
        if type(verified) is not dict:
            continue
        signature, statement = verified.get('signature'), verified.get('statement')
        if type(signature) is not dict or type(statement) is not dict:
            continue
        cert = signature.get('certificate')
        if type(cert) is not dict:
            continue
        predicate, subjects = statement.get('predicate'), statement.get('subject')
        if (cert.get('runInvocationURI') == 'https://github.com/' + job.repository + '/actions/runs/'
                + str(job.run_id) + '/attempts/' + str(job.run_attempt)
                and cert.get('sourceRepositoryIdentifier') == str(job.repository_id)
                and type(cert.get('sourceRepositoryURI')) is str
                and cert['sourceRepositoryURI'].casefold() == ('https://github.com/' + job.repository).casefold()
                and cert.get('sourceRepositoryDigest') == job.sha
                and cert.get('sourceRepositoryRef') == job.ref
                and cert.get('buildTrigger') == job.event_name
                and statement.get('predicateType') == policy.predicate_type
                and type(predicate) is dict and all(type(predicate.get(k)) is str and predicate[k] == v
                                                    for k, v in expected.items())
                and type(subjects) is list
                and any(type(subject) is dict and type(subject.get('digest')) is dict
                        and subject['digest'].get('sha256') == digest for subject in subjects)):
            matches.append(entry)
    _require(len(matches) == 1)
    identity = helper.attestation_identity(matches[0])
    _require(type(identity) is dict and identity == {'scheme': 'dsse-cert-sha256-v1',
                                                      'digest': policy.attestation_digest})


def _observe(policy, reader, graph):
    observation = reader.lookup(policy.expected_job)
    metadata = job_witness.ExpectedJob(**asdict(policy.expected_job), environment='metadata-only')
    job_witness._verify_attempt(observation, metadata)
    _require(graph(policy, observation, provenance.evidence_digest(policy)) is True)
    return observation


def _verify_artifact(policy, reader, credential):
    """Verify bounded artifact and attestation bytes for a pinned attempt.

    The caller must independently check the attempt state and graph before and
    after this routine. The reader's credential verifier brackets every CLI
    operation; already-issued requests still need a separately qualified fence.
    """
    _require(type(reader) is github_attempt_reader.GitHubAttemptReader
             and type(credential) is github_attempt_reader.ReadCredential
             and reader.matches_credential(credential) is True)
    token = credential.token
    _require(type(token) is str and 0 < len(token) <= 4096 and all(32 < ord(c) < 127 for c in token))
    with tempfile.TemporaryDirectory(prefix='repo-init-producer-artifact-') as root:
        verifier, gh = os.path.join(root, 'verify-artifact.py'), os.path.join(root, 'gh')
        provenance._snapshot(policy.verifier_path, policy.verifier_sha256, verifier)
        provenance._snapshot(policy.gh_path, policy.gh_sha256, gh, executable=True)
        helper = _helper(verifier)
        config = os.path.join(root, 'gh-config')
        os.mkdir(config, 0o700)
        env = {'PATH': root + os.pathsep + os.defpath, 'GH_TOKEN': token, 'GH_CONFIG_DIR': config,
               'GH_PROMPT_DISABLED': '1', 'LC_ALL': 'C'}

        def run(args, limit, timeout):
            reader._credential_check()
            result = _run_bounded([gh, *args], env, root, limit, timeout)
            reader._credential_check()
            return result

        helper.gh = lambda *args: run(args, MAX_METADATA, 30)
        helper.require_safe_gh_version()
        base = '/repos/' + policy.expected_job.repository + '/actions/artifacts/' + str(policy.artifact_id)
        artifact = _json(run(['api', '--hostname', 'github.com', '--method', 'GET', base], MAX_METADATA, 30),
                         MAX_METADATA)
        _require(type(artifact) is dict and type(artifact.get('id')) is int
                 and artifact['id'] == policy.artifact_id and artifact.get('expired') is False
                 and type(artifact.get('workflow_run')) is dict
                 and type(artifact['workflow_run'].get('id')) is int
                 and artifact['workflow_run']['id'] == policy.expected_job.run_id
                 and artifact.get('digest') == 'sha256:' + policy.archive_sha256
                 and type(artifact.get('size_in_bytes')) is int
                 and 0 < artifact['size_in_bytes'] <= MAX_ARCHIVE)
        archive = run(['api', '--hostname', 'github.com', '--method', 'GET', base + '/zip'], MAX_ARCHIVE, 60)
        _require(hashlib.sha256(archive).hexdigest() == policy.archive_sha256)
        bundle = _bundle(archive, policy.bundle_path)
        _require(hashlib.sha256(bundle).hexdigest() == policy.bundle_sha256)
        path = os.path.join(root, 'bundle')
        with open(path, 'xb') as output:
            output.write(bundle)
        raw = run(['attestation', 'verify', path, '--repo', policy.expected_job.repository,
                   '--hostname', 'github.com', '--signer-workflow', policy.signer_workflow,
                   '--signer-digest', policy.signer_digest, '--predicate-type', policy.predicate_type,
                   '--format', 'json'], MAX_VERIFIED, 120)
        _verified_attestation(policy, bundle, raw, helper)


class InProgressArtifactVerifier:
    """ProducerWitness evidence callback backed by pinned GitHub reads.

    Reader credential, immutable workflow and attempt are independently pinned.
    The required graph control proves the build/issuance handoff by the pinned
    job and excludes competing issuers and secret access. Neither artifact
    metadata nor a current job list establishes these facts. A workflow_run
    candidate also requires an independently protected verifier that resolves
    exact triggering observer/PR/H association and fresh eligibility; nested
    PR head fields cannot establish the event-time head. GitHub/CLI trust
    roots, signer custody, durable H history and admission remain separate.
    In particular the pinned GitHub CLI and its artifact-download redirect
    handling must be independently trusted to keep the reader token scoped.
    """
    def __init__(self, policy, reader, credential, verify_execution_graph, verify_candidate_association=None):
        provenance._validate_policy(policy)
        _require(type(reader) is github_attempt_reader.GitHubAttemptReader
                 and type(credential) is github_attempt_reader.ReadCredential
                 and reader.matches_credential(credential) is True
                 and job_witness._canonical(asdict(reader.expected)) == job_witness._canonical(asdict(policy.expected_job))
                 and reader.state == 'in_progress'
                 and callable(verify_execution_graph)
                 and (policy.expected_job.event_name != 'workflow_run'
                      or callable(verify_candidate_association)))
        self.candidate = verify_candidate_association
        self.policy, self.reader, self._credential, self.graph = policy, reader, credential, verify_execution_graph

    def __call__(self, policy, observed, evidence_digest):
        failed = False
        try:
            provenance._validate_policy(policy)
            _require(job_witness._canonical(asdict(policy)) == job_witness._canonical(asdict(self.policy))
                     and evidence_digest == provenance.evidence_digest(self.policy))
            metadata = job_witness.ExpectedJob(**asdict(policy.expected_job), environment='metadata-only')
            job_witness._verify_attempt(observed, metadata)
            def graph_with_candidate(current, observation, digest):
                if self.graph(current, observation, digest) is not True:
                    return False
                return (current.expected_job.event_name != 'workflow_run'
                        or self.candidate(current, observation, digest) is True)
            _require(graph_with_candidate(policy, observed, evidence_digest) is True)
            _observe(policy, self.reader, graph_with_candidate)
            _verify_artifact(policy, self.reader, self._credential)
            _observe(policy, self.reader, graph_with_candidate)
        except Exception:
            failed = True
        if failed:
            raise InProgressDenied('In-progress producer verification unavailable')
        return True
