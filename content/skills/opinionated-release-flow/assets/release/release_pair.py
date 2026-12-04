"""Fail-closed candidate/squash receipt pairing, not a release publisher.

Policy and all verification callbacks are separately configured trust anchors.
Parsing or matching receipt claims does not authenticate a signer, producer,
target, merge, or current authorization. No network or publication occurs here.
"""

from dataclasses import dataclass
import hashlib

import receipt


class PairDenied(Exception):
    """The evidence pair or one of its required controls was not verified."""


@dataclass(frozen=True)
class PairPolicy:
    """Trusted configuration; never derive these pins from request or receipt data."""

    repository_id: int
    pull_request: int
    base_ref: str
    head_ref: str
    final_head_sha: str
    squash_sha: str
    release_version: str
    candidate_stage_workflow: str
    candidate_stage_workflow_id: int
    squash_stage_workflow: str
    squash_stage_workflow_id: int
    candidate_producer_workflow: str
    candidate_producer_workflow_id: int
    squash_producer_workflow: str
    squash_producer_workflow_id: int
    target: str
    release_packages: tuple
    release_notes_digest: str


@dataclass(frozen=True)
class VerifiedPair:
    """The exact bytes checked; a publisher must publish these same asset bytes."""

    candidate_receipt: bytes
    squash_receipt: bytes
    assets: tuple
    inventory_digest: str
    release_notes_digest: str
    final_head_sha: str
    squash_sha: str

    def operation_identities(self):
        """Return #868 operation fields; provider must still verify each receipt."""
        return (receipt.operation_identity(receipt.parse_receipt(self.candidate_receipt)),
                receipt.operation_identity(receipt.parse_receipt(self.squash_receipt)))


def _require(condition):
    if not condition:
        raise PairDenied('Candidate-to-squash evidence not verified') from None


def _call_control(control, *args):
    # Discard callback exceptions and suppress ambient traceback context.
    try:
        return control(*args)
    except Exception:
        pass
    raise PairDenied('Candidate-to-squash control unavailable') from None


def verify_pair(policy, candidate_bytes, squash_bytes, assets, *,
                verify_signature, verify_provenance, verify_target, verify_merge):
    """Validate two authenticated receipts and the exact stable asset bytes.

    Each trusted signature callback receives the exact canonical receipt bytes
    and must independently establish signer-to-job binding and completed job
    success. Provenance and target callbacks independently verify the producer
    and actual target for those same bytes. The merge callback independently
    verifies authoritative reviewed merge H to S and the squash receipt's exact
    triggering-push run, attempt and before/after ancestry against the policy.
    Every callback must return literal True, not a truthy value; uncertainty is
    denial. These controls must not take trust roots from the supplied receipts.

    `assets` maps release asset names to immutable bytes read by a trusted caller.
    Only the squash inventory must match those bytes. Candidate and squash asset
    inventories may differ. This is a point-in-time check; a publisher must use
    the returned bytes and separately enforce authorization through publication.
    """
    try:
        _require(isinstance(policy, PairPolicy)
                 and all(callable(control) for control in
                         (verify_signature, verify_provenance, verify_target, verify_merge))
                 and type(assets) is dict and 0 < len(assets) <= receipt.MAX_ITEMS
                 and all(type(name) is str and type(data) is bytes for name, data in assets.items()))
        stable_assets = tuple(sorted(assets.items()))
        candidate = receipt.parse_receipt(candidate_bytes)
        squash = receipt.parse_receipt(squash_bytes)
        _require(candidate['mode'] == 'candidate' and squash['mode'] == 'squash'
                 and candidate_bytes != squash_bytes
                 and candidate['stage_run_id'] != squash['stage_run_id']
                 and candidate['stage_job_id'] != squash['stage_job_id']
                 and candidate['stage_check_run_id'] != squash['stage_check_run_id']
                 and type(policy.repository_id) is int and policy.repository_id > 0
                 and type(policy.pull_request) is int and policy.pull_request > 0
                 and all(type(value) is int and value > 0 for value in (
                     policy.candidate_stage_workflow_id, policy.squash_stage_workflow_id,
                     policy.candidate_producer_workflow_id, policy.squash_producer_workflow_id))
                 and type(policy.release_packages) is tuple and policy.release_packages
                 and policy.final_head_sha != policy.squash_sha)
        pins = {
            'repository_id': policy.repository_id, 'pull_request': policy.pull_request,
            'base_repository_id': policy.repository_id, 'head_repository_id': policy.repository_id,
            'base_ref': policy.base_ref, 'head_ref': policy.head_ref,
            'final_head_sha': policy.final_head_sha, 'release_version': policy.release_version,
            'target': policy.target,
        }
        _require(all(record[key] == expected for record in (candidate, squash)
                     for key, expected in pins.items())
                 and candidate['stage_workflow'] == policy.candidate_stage_workflow
                 and candidate['stage_workflow_id'] == policy.candidate_stage_workflow_id
                 and squash['stage_workflow'] == policy.squash_stage_workflow
                 and squash['stage_workflow_id'] == policy.squash_stage_workflow_id
                 and candidate['producer_workflow'] == policy.candidate_producer_workflow
                 and candidate['producer_workflow_id'] == policy.candidate_producer_workflow_id
                 and squash['producer_workflow'] == policy.squash_producer_workflow
                 and squash['producer_workflow_id'] == policy.squash_producer_workflow_id
                 and candidate['release_notes_digest'] == policy.release_notes_digest
                 and squash['release_notes_digest'] == policy.release_notes_digest
                 and tuple(candidate['release_packages']) == policy.release_packages
                 and tuple(squash['release_packages']) == policy.release_packages
                 and candidate['source_sha'] == policy.final_head_sha
                 and squash['source_sha'] == policy.squash_sha)
        actual_inventory = [
            {'name': name, 'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
            for name, data in stable_assets
        ]
        _require(actual_inventory == squash['asset_inventory']
                 and receipt.inventory_digest(actual_inventory) == squash['inventory_digest'])
        for data in (candidate_bytes, squash_bytes):
            _require(_call_control(verify_signature, data) is True)
            _require(_call_control(verify_provenance, data) is True)
            _require(_call_control(verify_target, data) is True)
        _require(_call_control(verify_merge, policy, candidate_bytes, squash_bytes) is True)
        return VerifiedPair(candidate_bytes, squash_bytes, stable_assets, squash['inventory_digest'],
                            policy.release_notes_digest, policy.final_head_sha, policy.squash_sha)
    except PairDenied:
        raise
    except Exception as error:
        raise PairDenied('Candidate-to-squash evidence unavailable') from error
