"""Unwired #868 evidence-provider adapter for a signed stage receipt.

The host must supply independently reviewed pins, receipt storage, job identity
resolution, GitHub reads, controller/provenance/target controls and witness key.
This module does not provision those controls or authorize a release by itself.
"""

import copy
from dataclasses import dataclass
import os
import re

import job_witness
import receipt as receipt_codec
import stage_receipt_verifier


@dataclass(frozen=True)
class StagePins:
    repository: str
    repository_id: int
    default_ref: str
    workflow_path: str
    workflow_id: int
    workflow_sha: str
    job_name: str
    environment: str
    event_names: tuple


@dataclass(frozen=True)
class ReceiptMaterial:
    """Receipt bytes and detached witness fetched by a trusted resolver."""

    receipt_bytes: bytes
    witness: dict


def _valid_pins(pins):
    return (type(pins) is StagePins and isinstance(pins.repository, str)
            and re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', pins.repository) is not None
            and type(pins.repository_id) is int and 0 < pins.repository_id < 10 ** 20
            and isinstance(pins.default_ref, str) and pins.default_ref.startswith('refs/heads/')
            and 11 < len(pins.default_ref) <= 255 and not any(c.isspace() for c in pins.default_ref)
            and isinstance(pins.workflow_path, str)
            and re.fullmatch(r'\.github/workflows/[A-Za-z0-9][A-Za-z0-9._-]{0,127}\.ya?ml',
                             pins.workflow_path) is not None
            and type(pins.workflow_id) is int and 0 < pins.workflow_id < 10 ** 20
            and isinstance(pins.workflow_sha, str)
            and re.fullmatch(r'[0-9a-f]{40}', pins.workflow_sha) is not None
            and isinstance(pins.job_name, str) and 0 < len(pins.job_name) <= 200
            and isinstance(pins.environment, str) and 0 < len(pins.environment) <= 100
            and type(pins.event_names) is tuple and len(pins.event_names) > 0
            and all(type(name) is str for name in pins.event_names)
            and len(set(pins.event_names)) == len(pins.event_names)
            and all(name in ('push', 'workflow_dispatch', 'workflow_run') for name in pins.event_names))


def _matches_identity(actual, expected):
    return (type(actual) is dict and set(actual) == set(expected)
            and all(type(actual[key]) is type(value) and actual[key] == value
                    for key, value in expected.items()))


def _run_matches(run, expected, pins):
    if type(run) is not dict:
        return False
    repository, head_repository = run.get('repository'), run.get('head_repository')
    return (type(run.get('id')) is int and run['id'] == expected.run_id
            and type(run.get('run_attempt')) is int and run['run_attempt'] == expected.run_attempt
            and type(run.get('workflow_id')) is int and run['workflow_id'] == expected.workflow_id
            and run.get('head_sha') == expected.sha and run.get('event') == expected.event_name
            and run.get('head_branch') == pins.default_ref[len('refs/heads/'):]
            and run.get('path') == pins.workflow_path
            and run.get('status') == 'completed' and run.get('conclusion') == 'success'
            and type(repository) is dict and type(repository.get('id')) is int
            and repository['id'] == pins.repository_id and repository.get('full_name') == pins.repository
            and type(head_repository) is dict and type(head_repository.get('id')) is int
            and head_repository['id'] == pins.repository_id
            and head_repository.get('full_name') == pins.repository)


class StageEvidenceProvider:
    """Expose the required ``verify_stage_receipt`` #868 evidence method.

    ``resolve_expected(snapshot, identity, run, github)`` must independently
    establish the actual stage controller and job; it cannot just copy receipt
    assertions. ``verify_controller(snapshot, expected, github)`` must confirm
    that exact controller/run remains eligible and reviewed. The material
    resolver returns ReceiptMaterial from trusted storage. The attempt lookup
    freshly reads complete run and job pages with the host's GitHub client.
    Release-context, provenance and historical-target controls receive
    ``(snapshot, bytes, github)`` and must independently verify evidence,
    returning literal True. The release-context control must independently
    resolve and compare the approved PR, refs, final head, squash, version and
    release notes; the #868 operation identity does not contain those fields.
    The key fingerprint and all callbacks are host trust anchors, not requester inputs.
    Callbacks are trusted not to mutate the internal snapshot, identity or run
    copies passed to them; those copies isolate caller-owned objects, not
    malicious or faulty configured callbacks.
    """

    def __init__(self, pins_by_kind, public_key, *, key_sha256, resolve_material, resolve_expected,
                 verify_controller, lookup_completed_attempt, verify_provenance,
                 verify_target, verify_release_context, openssl='/usr/bin/openssl'):
        dependencies = (resolve_material, resolve_expected, verify_controller,
                        lookup_completed_attempt, verify_provenance, verify_target,
                        verify_release_context)
        if (type(pins_by_kind) is not dict or set(pins_by_kind) != {'candidate', 'squash'}
                or not all(_valid_pins(pin) for pin in pins_by_kind.values())
                or len({(p.repository, p.repository_id, p.default_ref)
                        for p in pins_by_kind.values()}) != 1
                or not all(callable(value) for value in dependencies)
                or not isinstance(public_key, str) or not os.path.isabs(public_key)
                or type(key_sha256) is not str or re.fullmatch(r'[0-9a-f]{64}', key_sha256) is None
                or not isinstance(openssl, str) or not os.path.isabs(openssl)):
            raise ValueError('Stage evidence configuration unavailable')
        self.pins_by_kind = dict(pins_by_kind)
        self.public_key, self.openssl = public_key, openssl
        self.key_sha256 = key_sha256
        self.resolve_material, self.resolve_expected = resolve_material, resolve_expected
        self.verify_controller, self.lookup_completed_attempt = verify_controller, lookup_completed_attempt
        self.verify_provenance, self.verify_target = verify_provenance, verify_target
        self.verify_release_context = verify_release_context

    def verify_stage_receipt(self, snapshot, receipt, run, github):
        """Return True only for exact, independently verified evidence."""
        return self._verify(snapshot, receipt, run, github)

    def verify_publisher_receipt(self, snapshot, receipt_bytes, run, github):
        """Verify publisher-supplied bytes against one captured signed material.

        The host must independently resolve snapshot and run and bind them to
        this publication. A True result does not replace the pair's separate
        provenance, target, merge, writer and authorization controls.
        """
        try:
            if type(receipt_bytes) is not bytes:
                return False
            record = receipt_codec.parse_receipt(receipt_bytes)
            identity = receipt_codec.operation_identity(record)
            return self._verify(snapshot, identity, run, github, exact_bytes=receipt_bytes)
        except Exception:
            return False

    def _verify(self, snapshot, receipt, run, github, *, exact_bytes=None):
        try:
            if (type(snapshot) is not dict or type(receipt) is not dict or type(run) is not dict
                    or receipt.get('kind') not in self.pins_by_kind or github is None):
                return False
            pins = self.pins_by_kind[receipt['kind']]
            if (type(snapshot.get('repository_id')) is not int
                    or snapshot['repository_id'] != pins.repository_id
                    or snapshot.get('ref') != pins.default_ref):
                return False
            snapshot, identity, run = copy.deepcopy(snapshot), copy.deepcopy(receipt), copy.deepcopy(run)
            expected = self.resolve_expected(snapshot, identity, run, github)
            if (not isinstance(expected, job_witness.ExpectedJob)
                    or expected.repository != pins.repository
                    or expected.repository_id != pins.repository_id
                    or expected.ref != pins.default_ref
                    or expected.workflow_ref != (pins.repository + '/' + pins.workflow_path
                                                  + '@' + pins.default_ref)
                    or expected.workflow_id != pins.workflow_id
                    or expected.workflow_sha != pins.workflow_sha
                    or expected.job_name != pins.job_name
                    or expected.environment != pins.environment
                    or expected.event_name not in pins.event_names
                    or not _run_matches(run, expected, pins)
                    or self.verify_controller(snapshot, expected, github) is not True):
                return False
            material = self.resolve_material(snapshot, identity, run, github)
            if (type(material) is not ReceiptMaterial or type(material.receipt_bytes) is not bytes
                    or type(material.witness) is not dict
                    or (exact_bytes is not None and material.receipt_bytes != exact_bytes)):
                return False
            raw, witness = material.receipt_bytes, copy.deepcopy(material.witness)
            record = receipt_codec.parse_receipt(raw)
            if not _matches_identity(identity, receipt_codec.operation_identity(record)):
                return False
            verified = stage_receipt_verifier.verify_stage_receipt(
                raw, witness, expected, self.public_key, key_sha256=self.key_sha256, openssl=self.openssl,
                lookup_completed_attempt=lambda job: self.lookup_completed_attempt(github, job),
                verify_provenance=lambda data: self.verify_provenance(snapshot, data, github),
                verify_target=lambda data: self.verify_target(snapshot, data, github))
            return verified is True and self.verify_release_context(snapshot, raw, github) is True
        except Exception:
            return False
