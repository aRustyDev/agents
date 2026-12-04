"""Synthetic workflow_run candidate contracts; no live association authority."""
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release'))
import github_attempt_reader as reader
import producer_provenance as producer
import producer_in_progress as observer
import producer_history as history
import receipt
import test_producer_provenance as fixtures
import test_producer_witness as witness_fixtures
import producer_witness
from test_github_attempt_reader import Transport, WORKFLOW


class CandidateProducerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.ProducerProvenanceTests.setUpClass()
        witness_fixtures.ProducerWitnessTests.setUpClass()
    @classmethod
    def tearDownClass(cls):
        witness_fixtures.ProducerWitnessTests.tearDownClass()
        fixtures.ProducerProvenanceTests.tearDownClass()

    def setUp(self):
        self.f = fixtures.ProducerProvenanceTests('test_real_signature_exact_attempt_and_bounded_artifact_call')
        self.f.setUp()
        self.job = replace(self.f.expected, event_name='workflow_run')
        self.association = producer.CandidateAssociation(100, 23, 100, 100, 'refs/heads/main',
            'refs/heads/release/v1.2.3', 'a' * 40, 101, '.github/workflows/observer.yml',
            '4' * 40, '5' * 64, 'pull_request', 'observe', 102, 2, 103, 104,
            'sha256:' + '8' * 64, 'sha256:' + '9' * 64)
        self.policy = replace(self.f.policy, expected_job=self.job, candidate=self.association)
        self.envelope = self.f.sign(self.policy)
        self.data = self.f.data
        self.completed = self.make_reader('completed_success')
        self.running = self.make_reader('in_progress')

    def make_reader(self, state):
        return reader.GitHubAttemptReader(self.job, hashlib.sha256(WORKFLOW).hexdigest(), self.f.credential,
            state=state, verify_credential=lambda *_: True, clock=lambda: 100,
            transport=Transport(self.job, state=state))

    def verify(self, *, association=None, data=None, policy=None):
        return producer.verify_provenance(data or self.data, policy or self.policy, self.envelope,
            reader=self.completed, credential=self.f.credential, verify_execution_graph=lambda *_: True,
            verify_candidate_association=association, openssl=self.f.openssl)

    def test_requires_association_and_brackets_artifact(self):
        calls = []
        def check(policy, observation, digest):
            calls.append((policy.candidate, observation.run['run_attempt'], digest))
            return True
        with mock.patch.object(observer, '_verify_artifact') as artifact:
            with self.assertRaises(producer.ProducerDenied): self.verify()
            artifact.assert_not_called()
            self.assertTrue(self.verify(association=check))
            artifact.assert_called_once()
        self.assertEqual(calls, [(self.association, 2, producer.evidence_digest(self.policy))] * 2)
        calls.clear()
        def drift(*args):
            calls.append(args)
            return len(calls) == 1
        with mock.patch.object(observer, '_verify_artifact'):
            with self.assertRaises(producer.ProducerDenied): self.verify(association=drift)
        self.assertEqual(len(calls), 2)

    def test_receipt_and_witness_bind_candidate_and_observer(self):
        for field, bad in (('pull_request', 24), ('head_repository_id', 101),
                           ('head_ref', 'refs/heads/other'), ('base_ref', 'refs/heads/other'),
                           ('final_head_sha', 'b' * 40)):
            altered = dict(self.f.record, **{field: bad})
            if field == 'final_head_sha': altered.update(source_sha=bad, serving_revision=bad)
            with self.subTest(field=field), mock.patch.object(observer, '_verify_artifact') as artifact:
                with self.assertRaises((producer.ProducerDenied, receipt.ReceiptError)):
                    self.verify(association=lambda *_: True, data=receipt.encode_receipt(altered))
                artifact.assert_not_called()
        for field in ('observer_workflow_id', 'observer_run_id', 'observer_attempt', 'observer_job_id', 'observer_check_run_id'):
            changed = replace(self.association, **{field: getattr(self.association, field) + 1})
            modified = replace(self.policy, candidate=changed)
            self.assertNotEqual(producer.evidence_digest(self.policy), producer.evidence_digest(modified))
            with self.subTest(field=field), mock.patch.object(observer, '_verify_artifact'):
                with self.assertRaises(producer.ProducerDenied): self.verify(association=lambda *_: True, policy=modified)
        for field, value in (('observer_workflow', '.github/workflows/other.yml'),
                             ('observer_workflow_sha', '6' * 40), ('observer_workflow_sha256', '7' * 64),
                             ('observer_job_name', 'other'),
                             ('observer_projection_digest', 'sha256:' + 'a' * 64),
                             ('observer_witness_digest', 'sha256:' + 'b' * 64)):
            modified = replace(self.policy, candidate=replace(self.association, **{field: value}))
            self.assertNotEqual(producer.evidence_digest(self.policy), producer.evidence_digest(modified))
            with self.subTest(field=field), mock.patch.object(observer, '_verify_artifact'):
                with self.assertRaises(producer.ProducerDenied): self.verify(association=lambda *_: True, policy=modified)

    def test_fork_retarget_wrong_h_and_squash_mode_are_denied(self):
        for candidate in (replace(self.association, head_repository_id=101),
                          replace(self.association, base_ref='refs/heads/other'),
                          replace(self.association, final_head_sha='b' * 40),
                          replace(self.association, observer_attempt=True),
                          replace(self.association, observer_event='push'),
                          replace(self.association, observer_workflow_id=self.job.workflow_id),
                          replace(self.association, observer_run_id=self.job.run_id),
                          replace(self.association, observer_job_id=self.job.job_id),
                          replace(self.association, observer_check_run_id=self.job.check_run_id)):
            with self.subTest(candidate=candidate), self.assertRaises(producer.ProducerDenied):
                producer._validate_policy(replace(self.policy, candidate=candidate))
        squash = dict(self.f.record, mode='squash', source_sha='f' * 40, serving_revision='f' * 40,
                      triggering_push_run_id=30, triggering_push_attempt=1,
                      triggering_push_before_sha='1' * 40, triggering_push_sha='2' * 40)
        with mock.patch.object(observer, '_verify_artifact'):
            with self.assertRaises(producer.ProducerDenied):
                self.verify(association=lambda *_: True, data=receipt.encode_receipt(squash))
        with self.assertRaises(producer.ProducerDenied):
            producer._validate_policy(replace(self.policy, expected_job=replace(self.job, event_name='push')))

    def test_in_progress_requires_and_rechecks_association(self):
        with self.assertRaises(observer.InProgressDenied):
            observer.InProgressArtifactVerifier(self.policy, self.running, self.f.credential, lambda *_: True)
        calls = []
        def check(policy, observation, digest):
            calls.append((policy.candidate, observation.run['run_attempt'], digest))
            return True
        service = observer.InProgressArtifactVerifier(self.policy, self.running, self.f.credential,
                                                      lambda *_: True, check)
        observed = self.running.lookup(self.job)
        with mock.patch.object(observer, '_verify_artifact'):
            self.assertTrue(service(self.policy, observed, producer.evidence_digest(self.policy)))
        self.assertEqual(calls, [(self.association, 2, producer.evidence_digest(self.policy))] * 3)
        calls.clear()
        def drift(*args):
            calls.append(args)
            return len(calls) < 3
        service = observer.InProgressArtifactVerifier(self.policy, self.running, self.f.credential,
                                                      lambda *_: True, drift)
        with mock.patch.object(observer, '_verify_artifact'):
            with self.assertRaises(observer.InProgressDenied):
                service(self.policy, observed, producer.evidence_digest(self.policy))

    def test_synthetic_association_authority_denies_stale_fork_and_ambiguous_observer(self):
        # This models an independent authority; production implementation is not supplied.
        original = {'head': self.association.final_head_sha, 'head_repo': 100,
                    'base': self.association.base_ref, 'head_ref': self.association.head_ref,
                    'observer_attempt': self.association.observer_attempt, 'successful': True,
                    'linked': True, 'unique': True, 'open': True, 'event_head': self.association.final_head_sha}
        cases = (('head', 'b' * 40), ('head_repo', 101), ('base', 'refs/heads/other'),
                 ('head_ref', 'refs/heads/other'), ('observer_attempt', 3),
                 ('successful', False), ('linked', False), ('unique', False),
                 ('open', False), ('event_head', 'c' * 40))
        for field, value in cases:
            state = dict(original, **{field: value})
            def independent(policy, observation, digest):
                c = policy.candidate
                return (state['head'] == c.final_head_sha and state['event_head'] == c.final_head_sha
                        and state['head_repo'] == c.head_repository_id and state['base'] == c.base_ref
                        and state['head_ref'] == c.head_ref and state['observer_attempt'] == c.observer_attempt
                        and state['successful'] and state['linked'] and state['unique'] and state['open']
                        and digest == producer.evidence_digest(policy))
            with self.subTest(field=field), mock.patch.object(observer, '_verify_artifact') as artifact:
                with self.assertRaises(producer.ProducerDenied): self.verify(association=independent)
                artifact.assert_not_called()

    def test_history_cannot_sign_without_live_association(self):
        pins = history.Pins('sha256:' + hashlib.sha256(self.data).hexdigest(), self.policy)
        witness = json.dumps(self.envelope, sort_keys=True, separators=(',', ':')).encode('ascii')
        signer = mock.Mock(return_value=b'x' * 64)
        with mock.patch.object(observer, '_verify_artifact'):
            with self.assertRaises(history.HistoryDenied):
                history.capture(self.data, pins, witness, signer, reader=self.completed,
                    credential=self.f.credential, verify_execution_graph=lambda *_: True, openssl=self.f.openssl)
            signer.assert_not_called()
            result = history.capture(self.data, pins, witness, signer, reader=self.completed,
                credential=self.f.credential, verify_execution_graph=lambda *_: True,
                verify_candidate_association=lambda *_: True, openssl=self.f.openssl)
        self.assertIsInstance(result, history.HistoryRecord)
        signer.assert_called_once()


    def test_synthetic_end_to_end_witness_and_retained_history(self):
        w = witness_fixtures.ProducerWitnessTests('test_real_oidc_and_ed25519_producer_witness')
        w.setUp()
        policy = replace(self.policy, witness_public_key=w.public, witness_key_sha256=w.key)
        calls = []
        def association(policy_arg, observation, digest):
            calls.append((policy_arg.candidate, observation.run['run_attempt'], digest))
            return True
        in_progress = observer.InProgressArtifactVerifier(policy, self.running, self.f.credential,
                                                          lambda *_: True, association)
        service = producer_witness.ProducerWitness(policy, w.store, w.validator,
            lambda expected: self.running.lookup(expected), in_progress, w.real_signer,
            verify_candidate_association=association, clock=lambda: 100,
            nonce_factory=lambda _: 'f' * 64, openssl=w.openssl)
        digest = producer.evidence_digest(policy)
        with self.assertRaises(producer_witness.ProducerWitnessDenied):
            producer_witness.ProducerWitness(policy, w.store, w.validator,
                lambda expected: self.running.lookup(expected), lambda *_: True, w.real_signer,
                clock=lambda: 100, nonce_factory=lambda _: 'e' * 64, openssl=w.openssl)
        challenge = service.challenge(digest)
        claims = w.claims(challenge['audience'])
        claims['event_name'] = 'workflow_run'
        token = w.token(claims)
        pins = history.Pins('sha256:' + hashlib.sha256(self.data).hexdigest(), policy)
        with mock.patch.object(observer, '_verify_artifact'):
            envelope = service.sign(digest, challenge['nonce'], token)
            witness_bytes = json.dumps(envelope, sort_keys=True, separators=(',', ':')).encode('ascii')
            retained = history.capture(self.data, pins, witness_bytes, self.f.signer,
                reader=self.completed, credential=self.f.credential, verify_execution_graph=lambda *_: True,
                verify_candidate_association=association, openssl=self.f.openssl)
        verifier = history.HistoryVerifier((pins,), self.f.public, key_sha256=self.f.key,
            load_record=lambda _: retained, verify_history=lambda *_: True, openssl=self.f.openssl)
        self.assertTrue(verifier(self.data))
        self.assertGreaterEqual(len(calls), 5)
        self.assertTrue(all(item == (self.association, 2, digest) for item in calls))


if __name__ == '__main__': unittest.main()
