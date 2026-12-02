"""Synthetic linkage; independent event and history custody are not supplied."""
import copy
from dataclasses import replace
import hashlib
from pathlib import Path
import sys
import traceback
import unittest
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release'))
import github_attempt_reader as reader
import github_candidate_association as candidate
import job_witness
import pr_controller_link as link
import producer_provenance as producer
import test_github_attempt_reader as attempts
import test_github_candidate_association as candidate_fixtures
import test_github_pr_observer_reader as pr_fixtures
import test_pr_observer_completed as completed_fixtures


class PRControllerLinkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        completed_fixtures.CompletedPRObserverTests.setUpClass()

    @classmethod
    def tearDownClass(cls):
        completed_fixtures.CompletedPRObserverTests.tearDownClass()

    def setUp(self):
        self.f = completed_fixtures.CompletedPRObserverTests(
            'test_signed_witness_requires_completed_full_attempt_and_independent_history')
        self.f.setUp()
        self.e = self.f.e
        self.witness = job_witness._canonical(self.f.envelope)
        self.witness_digest = 'sha256:' + hashlib.sha256(self.witness).hexdigest()
        self.job = producer.ProducerJob('fixture/repo', 100, 31,
            'fixture/repo/.github/workflows/build.yml@refs/heads/main', '8' * 40,
            'refs/heads/main', '7' * 40, 'workflow_run', 34, 2, 32, 33, 'attest')
        self.c = producer.CandidateAssociation(100, self.e.pull_request, 100, 100,
            self.e.base_ref, self.e.head_ref, self.e.head_sha, self.e.workflow_id,
            self.e.workflow_path, self.e.workflow_sha, self.e.workflow_sha256,
            'pull_request', self.e.job_name, self.e.run_id, self.e.attempt,
            self.e.job_id, self.e.check_run_id, self.e.binding_digest, self.witness_digest)
        self.policy = producer.Policy(self.job, self.e.head_sha, 25, 'c' * 64,
            'bundle.zip', 'd' * 64, 'sha256:' + 'e' * 64,
            'fixture/repo/.github/workflows/build.yml', '8' * 40, 'https://example.invalid/predicate/v1',
            '/tmp/fixture-verifier', '1' * 64, '/tmp/fixture-gh', '2' * 64,
            self.f.p.public, self.f.p.key, self.c)
        self.observer_reader, _ = self.f.make_reader()
        self.event_calls, self.link_calls = [], []

    def controller_event(self, policy, observer, raw, first, second, runs, prs, jobs, digest):
        self.event_calls.append((policy, observer, raw, digest))
        return (policy == self.policy and observer == self.e and raw == self.witness
                and digest == producer.evidence_digest(self.policy)
                and first.run['id'] == second.run['id'] == self.job.run_id)

    def link_history(self, policy, observer, raw, digest):
        self.link_calls.append((policy, observer, raw, digest))
        return policy == self.policy and observer == self.e and raw == self.witness

    def bridge(self, **overrides):
        args = dict(policy=self.policy, observer=self.e, witness_bytes=self.witness,
            public_key=self.f.p.public, key_sha256=self.f.p.key, observer_reader=self.observer_reader,
            verify_observer_graph=self.f.graph, verify_observer_history=self.f.history,
            verify_controller_event=self.controller_event, verify_link_history=self.link_history,
            controller_state='completed_success', openssl=self.f.p.openssl)
        args.update(overrides)
        return link.PRControllerLink(**args)

    def association(self, verifier, mutate=None):
        transport = candidate_fixtures.CandidateTransport(self.job, self.c, mutate=mutate)
        credential = reader.ReadCredential(attempts.TOKEN, 101, 102, 1000)
        controller = reader.GitHubAttemptReader(self.job, hashlib.sha256(attempts.WORKFLOW).hexdigest(),
            credential, state='completed_success', verify_credential=lambda *_: True,
            clock=lambda: 100, transport=transport)
        adapter = candidate.GitHubCandidateAssociation(self.policy, controller, verify_event_link=verifier)
        return adapter, controller.lookup(self.job)

    def test_actual_completed_observer_and_candidate_adapter_bind_exact_witness(self):
        verifier = self.bridge()
        with mock.patch.object(candidate_fixtures, 'WORKFLOW', pr_fixtures.WORKFLOW):
            adapter, controller = self.association(verifier)
            self.assertTrue(adapter(self.policy, controller, producer.evidence_digest(self.policy)))
        self.assertEqual((len(self.f.graph_calls), len(self.f.history_calls)), (2, 2))
        self.assertEqual((len(self.event_calls), len(self.link_calls)), (1, 2))
        self.assertEqual(self.event_calls[0][2], self.witness)

    def test_observer_pins_and_exact_witness_are_required(self):
        altered = copy.deepcopy(self.f.envelope)
        altered['payload']['issued_at'] += 1
        for kwargs in ({'witness_bytes': job_witness._canonical(altered)},
                       {'witness_bytes': self.witness + b' '},
                       {'observer': replace(self.e, attempt=self.e.attempt + 1)},
                       {'observer': replace(self.e, head_sha='9' * 40)},
                       {'observer': replace(self.e, workflow_sha='9' * 40)},
                       {'observer': replace(self.e, binding_digest='sha256:' + '9' * 64)},
                       {'key_sha256': '0' * 64},
                       {'verify_controller_event': None}, {'verify_link_history': None}):
            with self.subTest(kwargs=kwargs):
                try:
                    verifier = self.bridge(**kwargs)
                    with mock.patch.object(candidate_fixtures, 'WORKFLOW', pr_fixtures.WORKFLOW):
                        adapter, controller = self.association(verifier)
                        adapter(self.policy, controller, producer.evidence_digest(self.policy))
                except (link.ControllerLinkDenied, candidate.CandidateReadDenied):
                    pass
                else:
                    self.fail('invalid linkage was accepted')

    def test_missing_or_drifting_protected_controls_deny(self):
        for kwargs in ({'verify_controller_event': lambda *_: False},
                       {'verify_link_history': lambda *_: False},
                       {'verify_observer_graph': lambda *_: False},
                       {'verify_observer_history': lambda *_: False}):
            verifier = self.bridge(**kwargs)
            with self.subTest(kwargs=kwargs), mock.patch.object(candidate_fixtures, 'WORKFLOW', pr_fixtures.WORKFLOW):
                adapter, controller = self.association(verifier)
                with self.assertRaises(candidate.CandidateReadDenied):
                    adapter(self.policy, controller, producer.evidence_digest(self.policy))

        calls = []
        def changed_history(*_):
            calls.append(1)
            return len(calls) == 1
        verifier = self.bridge(verify_link_history=changed_history)
        with mock.patch.object(candidate_fixtures, 'WORKFLOW', pr_fixtures.WORKFLOW):
            adapter, controller = self.association(verifier)
            with self.assertRaises(candidate.CandidateReadDenied):
                adapter(self.policy, controller, producer.evidence_digest(self.policy))
        self.assertEqual(len(calls), 2)

    def test_authority_cannot_change_pinned_controller_mode(self):
        holder = {}
        def change_mode(*_):
            holder['verifier']._state = 'in_progress'
            return True
        verifier = self.bridge(verify_controller_event=change_mode)
        holder['verifier'] = verifier
        with mock.patch.object(candidate_fixtures, 'WORKFLOW', pr_fixtures.WORKFLOW):
            adapter, controller = self.association(verifier)
            with self.assertRaises(candidate.CandidateReadDenied):
                adapter(self.policy, controller, producer.evidence_digest(self.policy))
        self.assertEqual(len(self.link_calls), 1)

    def test_duplicate_witness_json_and_sensitive_authority_error_deny(self):
        duplicate = b'{"payload":{},"payload":{},"signature":"x"}'
        changed = replace(self.policy, candidate=replace(self.c,
            observer_witness_digest='sha256:' + hashlib.sha256(duplicate).hexdigest()))
        with self.assertRaises(link.ControllerLinkDenied):
            self.bridge(policy=changed, witness_bytes=duplicate)

        def failure(*_):
            raise RuntimeError('synthetic-sensitive-value')
        verifier = self.bridge(verify_controller_event=failure)
        with mock.patch.object(candidate_fixtures, 'WORKFLOW', pr_fixtures.WORKFLOW):
            adapter, controller = self.association(verifier)
            try:
                adapter(self.policy, controller, producer.evidence_digest(self.policy))
            except candidate.CandidateReadDenied:
                self.assertNotIn('synthetic-sensitive-value', traceback.format_exc())
            else:
                self.fail('authority error should deny')

    def test_later_attempt_failed_job_or_controller_mismatch_deny(self):
        def later(path, query, value, _):
            if path.endswith('/actions/runs/' + str(self.e.run_id)):
                value['run_attempt'] += 1
            return value
        bad_reader, _ = self.f.make_reader(change=later)
        verifier = self.bridge(observer_reader=bad_reader)
        with mock.patch.object(candidate_fixtures, 'WORKFLOW', pr_fixtures.WORKFLOW):
            adapter, controller = self.association(verifier)
            with self.assertRaises(candidate.CandidateReadDenied):
                adapter(self.policy, controller, producer.evidence_digest(self.policy))
        verifier = self.bridge()
        with mock.patch.object(candidate_fixtures, 'WORKFLOW', pr_fixtures.WORKFLOW):
            adapter, controller = self.association(verifier)
            wrong = copy.deepcopy(controller)
            wrong.run['run_attempt'] += 1
            with self.assertRaises(link.ControllerLinkDenied):
                verifier(self.policy, controller, wrong, ({}, {}, {}, {}), ({}, {}), (),
                         producer.evidence_digest(self.policy))

    def test_controller_drift_during_observer_verification_denies(self):
        with mock.patch.object(candidate_fixtures, 'WORKFLOW', pr_fixtures.WORKFLOW):
            _, controller = self.association(self.bridge())
        def drift(*_):
            controller.run['head_sha'] = '9' * 40
            return True
        verifier = self.bridge(verify_observer_graph=drift)
        with self.assertRaises(link.ControllerLinkDenied):
            verifier(self.policy, controller, copy.deepcopy(controller), ({}, {}, {}, {}), ({}, {}), (),
                     producer.evidence_digest(self.policy))
        self.assertEqual(self.event_calls, [])


if __name__ == '__main__':
    unittest.main()
