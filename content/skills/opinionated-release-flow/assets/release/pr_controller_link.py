"""Bind an exact signed PR observer witness to a candidate controller.

This adapter is not an event-capture service or a durable authority. The
separately protected controls must authenticate the controller's actual
workflow_run event and graph and protect replay/freshness and ordering. A
signed observer assertion, matching GitHub metadata, or a positive callback
alone does not establish those facts.
"""

import copy
from dataclasses import asdict
import hashlib
import json

import job_witness
import pr_job_identity
import pr_observer_completed
import producer_provenance
import stage_receipt_verifier


class ControllerLinkDenied(Exception):
    """The pinned observer/controller link or an independent control failed."""


def _require(value):
    if not value:
        raise ControllerLinkDenied('PR controller link denied') from None


def _unique(pairs):
    result = {}
    for key, value in pairs:
        _require(key not in result)
        result[key] = value
    return result


def _envelope(raw):
    _require(type(raw) is bytes and 0 < len(raw) <= 131072)
    value = json.loads(raw.decode('ascii'), object_pairs_hook=_unique,
                       parse_constant=lambda _: _require(False))
    _require(type(value) is dict and job_witness._canonical(value) == raw)
    return value


def _same_candidate(policy, observer):
    producer_provenance._validate_policy(policy)
    _require(policy.expected_job.event_name == 'workflow_run')
    c = policy.candidate
    pr_job_identity._validate_expected(observer)
    _require(type(observer) is pr_job_identity.ExpectedPRJob
             and observer.repository == policy.expected_job.repository
             and observer.repository_id == c.repository_id
             and c.repository_id == c.base_repository_id == c.head_repository_id
             and observer.pull_request == c.pull_request
             and observer.base_ref == c.base_ref and observer.head_ref == c.head_ref
             and observer.head_sha == c.final_head_sha == policy.source_sha
             and observer.workflow_id == c.observer_workflow_id
             and observer.workflow_path == c.observer_workflow
             and observer.workflow_sha == c.observer_workflow_sha
             and observer.workflow_sha256 == c.observer_workflow_sha256
             and c.observer_event == 'pull_request'
             and observer.job_name == c.observer_job_name
             and observer.run_id == c.observer_run_id and observer.attempt == c.observer_attempt
             and observer.job_id == c.observer_job_id and observer.check_run_id == c.observer_check_run_id
             and observer.binding_digest == c.observer_projection_digest)


class PRControllerLink:
    """A callback for GitHubCandidateAssociation with separately protected controls.

    The host pins the exact canonical observer envelope and key independently of
    a requester. The completed observer reader and its graph/history controls
    must establish the latest full successful attempt, event truth, replay and
    retained witness. ``verify_controller_event`` must independently authenticate
    the actual controller event, its exact attempt/check and execution graph,
    and its triggering observer run/attempt and this exact witness digest.
    ``verify_link_history`` must idempotently verify a previously durable,
    single-use link record with freshness/anti-rollback, generation and
    H-before-S ordering; the admission and journal writer are separate. Neither this
    class nor these callback interfaces provides custody, event capture, a
    durable store, an authorization fence or protection from ABA. The caller
    must maintain the qualified writer fence through publication.
    """

    def __init__(self, policy, observer, witness_bytes, public_key, *, key_sha256,
                 observer_reader, verify_observer_graph, verify_observer_history,
                 verify_controller_event, verify_link_history, controller_state,
                 openssl='/usr/bin/openssl'):
        try:
            _same_candidate(policy, observer)
            _require(type(witness_bytes) is bytes and 0 < len(witness_bytes) <= 131072
                     and 'sha256:' + hashlib.sha256(witness_bytes).hexdigest() == policy.candidate.observer_witness_digest
                     and all(callable(value) for value in (verify_observer_graph, verify_observer_history,
                                                           verify_controller_event, verify_link_history))
                     and type(controller_state) is str
                     and controller_state in ('in_progress', 'completed_success')
                     and type(public_key) is str and type(key_sha256) is str
                     and type(openssl) is str and openssl)
            _envelope(witness_bytes)
            # Retain validated concrete dataclass types in the private copy.
            self._policy = copy.deepcopy(policy)
            self._observer = pr_job_identity.ExpectedPRJob(**asdict(observer))
            self._policy_bytes = job_witness._canonical(asdict(policy))
            self._observer_bytes = job_witness._canonical(asdict(observer))
            self._witness = witness_bytes
            self._key, self._key_sha256, self._reader = public_key, key_sha256, observer_reader
            self._observer_graph, self._observer_history = verify_observer_graph, verify_observer_history
            self._controller_event, self._link_history = verify_controller_event, verify_link_history
            self._state, self._openssl = controller_state, openssl
            self._config = (public_key, key_sha256, controller_state, openssl)
            self._controls = (observer_reader, verify_observer_graph, verify_observer_history,
                              verify_controller_event, verify_link_history)
            return
        except Exception:
            pass
        raise ControllerLinkDenied('PR controller link configuration unavailable') from None

    def _unchanged(self, policy):
        _require(job_witness._canonical(asdict(policy)) == self._policy_bytes
                 and job_witness._canonical(asdict(self._policy)) == self._policy_bytes
                 and job_witness._canonical(asdict(self._observer)) == self._observer_bytes
                 and 'sha256:' + hashlib.sha256(self._witness).hexdigest()
                     == self._policy.candidate.observer_witness_digest
                 and (self._key, self._key_sha256, self._state, self._openssl) == self._config
                 and all(a is b for a, b in zip(
                     (self._reader, self._observer_graph, self._observer_history,
                      self._controller_event, self._link_history), self._controls)))
        _same_candidate(self._policy, self._observer)

    def _controller(self, observation):
        e = self._policy.expected_job
        metadata = job_witness.ExpectedJob(**asdict(e), environment='metadata-only')
        if self._state == 'in_progress':
            job_witness._verify_attempt(observation, metadata)
        else:
            prefix, suffix = metadata.repository + '/', '@' + metadata.ref
            path = metadata.workflow_ref[len(prefix):-len(suffix)]
            stage_receipt_verifier._completed_attempt(observation, metadata, path)

    def __call__(self, policy, controller_first, controller_second, observer_runs,
                 prs, jobs, evidence_digest):
        try:
            self._unchanged(policy)
            _require(evidence_digest == producer_provenance.evidence_digest(self._policy)
                     and type(observer_runs) is tuple and len(observer_runs) == 4
                     and type(prs) is tuple and len(prs) == 2 and type(jobs) is tuple)
            self._controller(controller_first)
            self._controller(controller_second)
            # A valid signature issued while a job was running is insufficient:
            # independently read its latest full successful attempt and graph.
            _require(pr_observer_completed.verify_completed(
                _envelope(self._witness), self._observer, self._key,
                key_sha256=self._key_sha256, reader=self._reader,
                verify_event_graph=self._observer_graph, verify_history=self._observer_history,
                openssl=self._openssl) is True)
            self._unchanged(policy)
            self._controller(controller_first)
            self._controller(controller_second)
            def history():
                return self._link_history(copy.deepcopy(self._policy), copy.deepcopy(self._observer),
                                          self._witness, evidence_digest)
            _require(history() is True)
            self._unchanged(policy)
            args = (copy.deepcopy(self._policy), copy.deepcopy(self._observer), self._witness,
                    copy.deepcopy(controller_first), copy.deepcopy(controller_second),
                    copy.deepcopy(observer_runs), copy.deepcopy(prs), copy.deepcopy(jobs), evidence_digest)
            _require(self._controller_event(*args) is True)
            self._unchanged(policy)
            self._controller(controller_first)
            self._controller(controller_second)
            _require(history() is True)
            self._unchanged(policy)
            return True
        except Exception:
            pass
        raise ControllerLinkDenied('PR controller link unavailable') from None
