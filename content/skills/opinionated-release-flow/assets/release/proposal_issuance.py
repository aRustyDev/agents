"""Guarded GitHub App proposal commit and exact-commit issuance material.

The host must supply independently qualified admission, current authorization,
App identity, signature, response attribution and durable writer controls.
This module does not issue an attestation, open a PR, protect a branch or
provision those controls. A response or mutable branch head alone is not proof
of App attribution. The private key remains in the GitHub release environment.
"""
import base64
from dataclasses import dataclass
import hashlib
import json
import re
from urllib import request

import receipt


class ProposalDenied(Exception):
    pass


class ProposalUncertain(ProposalDenied):
    """A write may have happened; require independently verified recovery."""


PREDICATE_TYPE = 'https://github.com/aRustyDev/agents/attestations/git-commit-issuance/v1'
QUERY = '''mutation CreateProposal($input: CreateCommitOnBranchInput!) {
  createCommitOnBranch(input: $input) {
    clientMutationId
    commit { oid }
    ref { name target { oid } }
  }
}'''


def _require(value):
    if not value:
        raise ProposalDenied('Proposal issuance denied')


def _canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False,
                      separators=(',', ':')).encode('ascii')


def _positive(value):
    return type(value) is int and 0 < value <= receipt.MAX_ID


def _sha(value):
    return type(value) is str and re.fullmatch(r'[0-9a-f]{40}', value) is not None


def _digest(data):
    return 'sha256:' + hashlib.sha256(data).hexdigest()


def _path(value):
    if (type(value) is not str or not 0 < len(value) <= 512 or value.startswith('/')
            or '\\' in value or any(not 32 < ord(c) < 127 for c in value)):
        return False
    parts = value.split('/')
    if any(not part or part in ('.', '..') or part.startswith('.') for part in parts):
        return False
    return all(re.fullmatch(r'[A-Za-z0-9_+.-]+', part) for part in parts)


@dataclass(frozen=True)
class Policy:
    """Pinned by an independent trusted host, never from a requested PR."""
    repository: str
    repository_id: int
    app_id: int
    installation_id: int
    base_ref: str
    base_sha: str
    proposal_ref: str
    expected_head_sha: str
    release_version: str
    writer_workflow: str
    writer_workflow_id: int
    writer_workflow_sha: str
    writer_run_sha: str
    writer_run_id: int
    writer_attempt: int
    writer_job_id: int
    writer_check_run_id: int
    allowed_paths: tuple
    manifest_digest: str
    message_body: str


@dataclass(frozen=True)
class PreparedProposal:
    binding: bytes
    request_body: bytes
    operation_id: str
    manifest_digest: str


def prepare(policy, files):
    """Build exact deterministic request bytes; this performs no GitHub writes."""
    try:
        _require(type(policy) is Policy and type(policy.repository) is str
                 and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}', policy.repository)
                 and policy.repository.split('/')[1] not in ('.', '..')
                 and all(_positive(value) for value in (policy.repository_id, policy.app_id, policy.installation_id,
                     policy.writer_workflow_id, policy.writer_run_id, policy.writer_attempt,
                     policy.writer_job_id, policy.writer_check_run_id))
                 and receipt._git_ref(policy.base_ref) and receipt._git_ref(policy.proposal_ref)
                 and policy.base_ref != policy.proposal_ref and _sha(policy.base_sha)
                 and _sha(policy.expected_head_sha) and receipt._match(receipt._VERSION, policy.release_version)
                 and receipt._match(receipt._WORKFLOW, policy.writer_workflow)
                 and _sha(policy.writer_workflow_sha) and _sha(policy.writer_run_sha)
                 and type(policy.allowed_paths) is tuple and 0 < len(policy.allowed_paths) <= 50
                 and all(_path(path) for path in policy.allowed_paths)
                 and list(policy.allowed_paths) == sorted(set(policy.allowed_paths))
                 and not any(other.startswith(path + '/') for path in policy.allowed_paths
                             for other in policy.allowed_paths)
                 and type(policy.manifest_digest) is str
                 and re.fullmatch(r'sha256:[0-9a-f]{64}', policy.manifest_digest)
                 and type(policy.message_body) is str and len(policy.message_body.encode('utf-8')) <= 65536
                 and '\x00' not in policy.message_body and '\r' not in policy.message_body)
        _require(type(files) is dict and set(files) == set(policy.allowed_paths)
                 and all(type(value) is bytes and 0 < len(value) <= 1024 * 1024 for value in files.values())
                 and sum(len(value) for value in files.values()) <= 4 * 1024 * 1024)
        inventory = [{'path': path, 'size': len(files[path]), 'sha256': hashlib.sha256(files[path]).hexdigest()}
                     for path in policy.allowed_paths]
        manifest_digest = _digest(_canonical(inventory))
        _require(manifest_digest == policy.manifest_digest)
        binding = _canonical({'type': 'repo-init.proposal-operation.v1', 'repository': policy.repository,
            'repository_id': policy.repository_id, 'app_id': policy.app_id, 'installation_id': policy.installation_id,
            'base_ref': policy.base_ref, 'base_sha': policy.base_sha, 'proposal_ref': policy.proposal_ref,
            'expected_head_sha': policy.expected_head_sha, 'release_version': policy.release_version,
            'writer_workflow': policy.writer_workflow, 'writer_workflow_id': policy.writer_workflow_id,
            'writer_workflow_sha': policy.writer_workflow_sha, 'writer_run_sha': policy.writer_run_sha,
            'writer_run_id': policy.writer_run_id, 'writer_attempt': policy.writer_attempt,
            'writer_job_id': policy.writer_job_id, 'writer_check_run_id': policy.writer_check_run_id,
            'manifest_digest': manifest_digest, 'message_body_sha256': _digest(policy.message_body.encode('utf-8'))})
        operation_id = 'repo-init-proposal-' + hashlib.sha256(binding).hexdigest()
        additions = [{'path': path, 'contents': base64.b64encode(files[path]).decode('ascii')}
                     for path in policy.allowed_paths]
        variables = {'input': {'branch': {'repositoryNameWithOwner': policy.repository,
                                         'branchName': policy.proposal_ref[len('refs/heads/'):]},
                     'expectedHeadOid': policy.expected_head_sha,
                     'message': {'headline': 'chore(release): ' + policy.release_version,
                                 'body': policy.message_body},
                     'fileChanges': {'additions': additions}, 'clientMutationId': operation_id}}
        return PreparedProposal(binding, _canonical({'query': QUERY, 'variables': variables}),
                                operation_id, manifest_digest)
    except ProposalDenied:
        raise
    except Exception:
        raise ProposalDenied('Proposal preparation denied') from None


class _NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class GitHubProposalClient:
    """Fixed GitHub.com endpoint; caller controls a repository-scoped App token."""
    def __init__(self, repository, repository_id, token):
        _require(type(repository) is str and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}', repository)
                 and _positive(repository_id) and type(token) is str and 0 < len(token) <= 4096
                 and all(32 < ord(c) < 127 for c in token))
        self.repository, self.repository_id, self._token = repository, repository_id, token
        self._opener = request.build_opener(request.ProxyHandler({}), _NoRedirect())

    def _send(self, request_body):
        req = request.Request('https://api.github.com/graphql', data=request_body, method='POST', headers={
            'Authorization': 'Bearer ' + self._token, 'Content-Type': 'application/json',
            'Accept': 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28',
            'User-Agent': 'repo-init-proposal-writer'})
        try:
            with self._opener.open(req, timeout=30) as response:
                data = response.read(1024 * 1024 + 1)
                _require(response.status == 200 and 0 < len(data) <= 1024 * 1024)
                return data
        except Exception:
            raise ProposalUncertain('Proposal write outcome is uncertain') from None


def _unique(pairs):
    value = {}
    for key, item in pairs:
        _require(key not in value)
        value[key] = item
    return value


def _response(data, policy, prepared):
    _require(type(data) is bytes and 0 < len(data) <= 1024 * 1024)
    try:
        decoded = json.loads(data.decode('utf-8'), object_pairs_hook=_unique,
                             parse_constant=lambda _: (_ for _ in ()).throw(ProposalDenied('Invalid response')))
        _require(type(decoded) is dict and set(decoded) == {'data'} and type(decoded['data']) is dict
                 and set(decoded['data']) == {'createCommitOnBranch'})
        result = decoded['data']['createCommitOnBranch']
        _require(type(result) is dict and set(result) == {'clientMutationId', 'commit', 'ref'}
                 and result['clientMutationId'] == prepared.operation_id
                 and type(result['commit']) is dict and set(result['commit']) == {'oid'}
                 and _sha(result['commit']['oid']) and result['commit']['oid'] != policy.expected_head_sha
                 and type(result['ref']) is dict and set(result['ref']) == {'name', 'target'}
                 and result['ref']['name'] == policy.proposal_ref[len('refs/heads/'):]
                 and type(result['ref']['target']) is dict and set(result['ref']['target']) == {'oid'}
                 and result['ref']['target']['oid'] == result['commit']['oid'])
        return result['commit']['oid']
    except Exception:
        raise ProposalUncertain('Proposal write response is uncertain') from None


def issue(policy, files, client, *, guard, authorize, verify_app_identity,
          verify_response_attribution, verify_signature, verify_committed_changes):
    """Create one App commit and return unsigned exact-commit attestation inputs.

    The qualified guard's ``begin(binding)`` must durably reserve the one
    repository-scoped train across all proposal, RC and stable operations,
    including different bindings and attempts, and return a ticket. The
    ticket's ``confirm()``, ``record_response(sha,
    response_digest)``, ``mark_issuance_pending(sha, material_digest)`` and
    ``quarantine()`` must persist across crashes; pending or quarantined work
    must reject all new writers until independently reconciled. They return
    literal True. A crash after begin stays pending even before send.

    ``authorize(policy, prepared, effect)`` independently verifies admission,
    current base/PR state, the pinned workflow/run revisions, attempt, job and
    check identity, approved executed graph, and effect-bound authority.
    ``verify_app_identity`` verifies the authenticated App and installation
    for this client.
    ``verify_response_attribution`` establishes that these exact request and
    response bytes came from that authenticated mutation, never a later branch
    lookup. ``verify_signature`` independently checks GitHub's signature on
    the exact returned SHA. ``verify_committed_changes`` independently checks
    that commit's parent, complete permitted diff, file modes and exact bytes. All controls
    must be protected, independently qualified and return literal True.

    A successful result is unsigned material, not an issuance attestation.
    The ticket remains issuance-pending until a separately qualified signer and
    recovery authority completes the handoff. No defaults enable production.
    """
    prepared = prepare(policy, files)
    _require(isinstance(client, GitHubProposalClient) and client.repository == policy.repository
             and client.repository_id == policy.repository_id
             and callable(getattr(guard, 'begin', None))
             and all(callable(fn) for fn in (authorize, verify_app_identity, verify_response_attribution,
                                               verify_signature, verify_committed_changes)))
    failed = False
    try:
        ticket = guard.begin(prepared.binding)
    except Exception:
        failed = True
    if failed:
        raise ProposalDenied('Proposal writer reservation unavailable')
    _require(all(callable(getattr(ticket, name, None)) for name in
                 ('confirm', 'record_response', 'mark_issuance_pending', 'quarantine')))
    failed = False
    try:
        _require(ticket.confirm() is True
                 and verify_app_identity(policy, client) is True
                 and authorize(policy, prepared, 'create-commit') is True
                 and ticket.confirm() is True)
        response_bytes = client._send(prepared.request_body)
        created = _response(response_bytes, policy, prepared)
        response_digest = _digest(response_bytes)
        _require(ticket.record_response(created, response_digest) is True and ticket.confirm() is True)
        _require(verify_app_identity(policy, client) is True
                 and verify_response_attribution(policy, prepared, response_bytes, created) is True
                 and verify_signature(policy, created) is True
                 and verify_committed_changes(policy, prepared, created) is True
                 and authorize(policy, prepared, 'issuance-pending') is True and ticket.confirm() is True)
        subject = ('repo-init/git-commit/' + str(policy.repository_id) + '/' + created + '\n').encode('utf-8')
        predicate = _canonical({'app_id': policy.app_id, 'installation_id': policy.installation_id,
            'repository_id': policy.repository_id, 'source_ref': policy.proposal_ref, 'commit_sha': created,
            'writer_run_id': policy.writer_run_id, 'writer_attempt': policy.writer_attempt})
        material = {'predicate_type': PREDICATE_TYPE, 'subject': subject, 'predicate': predicate,
                    'commit_sha': created, 'operation_id': prepared.operation_id,
                    'manifest_digest': prepared.manifest_digest, 'response_digest': response_digest}
        material_digest = _digest(_canonical({'predicate_type': PREDICATE_TYPE,
            'subject_sha256': _digest(subject), 'predicate_sha256': _digest(predicate),
            'operation_id': prepared.operation_id, 'response_digest': response_digest}))
        _require(ticket.mark_issuance_pending(created, material_digest) is True and ticket.confirm() is True)
    except Exception:
        failed = True
    if failed:
        # Persist quarantine even for an uncertain failure before send. The
        # authority may clear it only after independently proving settlement.
        try:
            quarantined = ticket.quarantine() is True
        except Exception:
            quarantined = False
        if not quarantined:
            raise ProposalUncertain('Proposal outcome and quarantine are uncertain')
        raise ProposalUncertain('Proposal outcome requires independent reconciliation')
    return material
