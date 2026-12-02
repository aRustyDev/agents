"""Synthetic controller capture; event truth and authority are not supplied."""
import copy
import hashlib
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release'))
import controller_event_witness as capture
import github_candidate_association as candidate
import job_witness
import producer_provenance as producer
import test_github_candidate_association as candidate_fixtures
import test_github_pr_observer_reader as pr_fixtures
import test_pr_controller_link as link_fixtures
import test_producer_witness as issuer_fixtures


class ControllerEventWitnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        link_fixtures.PRControllerLinkTests.setUpClass()
        issuer_fixtures.ProducerWitnessTests.setUpClass()

    @classmethod
    def tearDownClass(cls):
        issuer_fixtures.ProducerWitnessTests.tearDownClass()
        link_fixtures.PRControllerLinkTests.tearDownClass()

    def setUp(self):
        self.link = link_fixtures.PRControllerLinkTests('test_actual_completed_observer_and_candidate_adapter_bind_exact_witness')
        self.link.setUp()
        self.oidc = issuer_fixtures.ProducerWitnessTests('test_real_oidc_and_ed25519_producer_witness')
        self.oidc.setUp()
        self.job, self.policy, self.observer = self.link.job, self.link.policy, self.link.e
        self.witness = self.link.witness
        self.workflow_digest = '1' * 64
        c = self.policy.candidate
        side = lambda ref: {'ref': ref[len('refs/heads/'):], 'repo': {'id': c.repository_id}}
        self.event = {'action': 'completed', 'repository': {'id': c.repository_id, 'full_name': self.job.repository},
            'workflow_run': {'id': c.observer_run_id, 'run_attempt': c.observer_attempt,
                'workflow_id': c.observer_workflow_id, 'event': 'pull_request', 'status': 'completed',
                'conclusion': 'success', 'head_sha': c.final_head_sha,
                'head_branch': c.head_ref[len('refs/heads/'):], 'head_repository': {'id': c.repository_id},
                'pull_requests': [{'number': c.pull_request, 'head': side(c.head_ref), 'base': side(c.base_ref)}]}}
        self.raw = job_witness._canonical(self.event)
        self.event_sha = 'sha256:' + hashlib.sha256(self.raw).hexdigest()
        self.store = issuer_fixtures.Store()
        self.signed, self.captures = [], []
        self.capture_result = True
        self.run = {'id': self.job.run_id, 'run_attempt': self.job.run_attempt, 'workflow_id': self.job.workflow_id,
            'head_sha': self.job.sha, 'event': 'workflow_run', 'head_branch': 'main',
            'path': '.github/workflows/build.yml', 'status': 'in_progress', 'conclusion': None,
            'repository': {'id': 100, 'full_name': 'fixture/repo'},
            'head_repository': {'id': 100, 'full_name': 'fixture/repo'}}
        self.job_data = {'id': self.job.job_id, 'run_id': self.job.run_id, 'run_attempt': self.job.run_attempt,
            'head_sha': self.job.sha, 'check_run_url': 'https://api.github.com/repos/fixture/repo/check-runs/33',
            'name': self.job.job_name, 'status': 'in_progress', 'conclusion': None}

    def lookup(self, _):
        listing = SimpleNamespace(complete=True, run_id=self.job.run_id, attempt=self.job.run_attempt,
                                  total_count=1, jobs=[copy.deepcopy(self.job_data)])
        return job_witness.AttemptObservation(copy.deepcopy(self.run), listing)

    def trusted_capture(self, policy, observer, witness, raw, observation, workflow_digest, digest):
        self.captures.append((policy, observer, witness, raw, workflow_digest, digest))
        return self.capture_result

    def sign(self, data):
        self.signed.append(data)
        return self.oidc.real_signer(data)

    def service(self, **overrides):
        args = dict(policy=self.policy, observer=self.observer, witness_bytes=self.witness, event_sha256=self.event_sha,
            nonce_store=self.store, validator_factory=self.oidc.validator, job_lookup=self.lookup,
            verify_capture=self.trusted_capture, signer=self.sign, public_key=self.oidc.public, key_sha256=self.oidc.key,
            controller_workflow_sha256=self.workflow_digest, observer_public_key=self.link.f.p.public,
            observer_key_sha256=self.link.f.p.key, observer_reader=self.link.observer_reader,
            verify_observer_graph=self.link.f.graph, verify_observer_history=self.link.f.history,
            clock=lambda: self.oidc.now, nonce_factory=lambda _: 'f' * 64, openssl=self.oidc.openssl)
        args.update(overrides)
        return capture.ControllerEventWitness(**args)

    def token(self, challenge, **changes):
        e = self.job
        claims = {'iss': job_witness.ISSUER, 'aud': challenge['audience'], 'iat': 90, 'nbf': 90, 'exp': 110,
            'repository': e.repository, 'repository_id': str(e.repository_id), 'workflow_ref': e.workflow_ref,
            'workflow_sha': e.workflow_sha, 'ref': e.ref, 'sha': e.sha, 'event_name': 'workflow_run',
            'run_id': str(e.run_id), 'run_attempt': str(e.run_attempt), 'check_run_id': str(e.check_run_id)}
        claims.update(changes)
        return self.oidc.token(claims)

    def verify_envelope(self, envelope, **overrides):
        kw = dict(key_sha256=self.oidc.key, controller_workflow_sha256=self.workflow_digest, openssl=self.oidc.openssl)
        kw.update(overrides)
        return capture.verify_witness(envelope, self.policy, self.observer, self.witness,
                                      self.event_sha, self.oidc.public, **kw)

    def test_signed_capture_and_link_require_separate_authorities(self):
        service = self.service()
        challenge = service.challenge(); token = self.token(challenge)
        envelope = service.sign(challenge['nonce'], token, self.raw)
        self.assertTrue(self.verify_envelope(envelope))
        self.assertNotIn(token, repr(envelope)); self.assertNotIn(self.raw.decode(), repr(envelope))
        self.assertEqual(len(self.signed), 1); self.assertEqual(len(self.captures), 3)
        with self.assertRaises(capture.ControllerEventDenied): service.sign(challenge['nonce'], token, self.raw)
        with self.assertRaises(capture.ControllerEventDenied): service.challenge()
        history = mock.Mock(return_value=True)
        verifier = capture.ControllerEventLinkVerifier(self.policy, self.observer, self.witness, self.event_sha,
            job_witness._canonical(envelope), self.oidc.public, key_sha256=self.oidc.key,
            controller_workflow_sha256=self.workflow_digest, verify_capture_history=history, openssl=self.oidc.openssl)
        bridge = self.link.bridge(verify_controller_event=verifier)
        with mock.patch.object(candidate_fixtures, 'WORKFLOW', pr_fixtures.WORKFLOW):
            adapter, observation = self.link.association(bridge)
            self.assertTrue(adapter(self.policy, observation, producer.evidence_digest(self.policy)))
        history.assert_called_once()

    def test_claims_and_event_conflicts_never_sign(self):
        for field, value in (('run_attempt', '1'), ('check_run_id', '99'), ('environment', 'release')):
            self.setUp(); service = self.service(); challenge = service.challenge()
            with self.subTest(field=field), self.assertRaises(capture.ControllerEventDenied):
                service.sign(challenge['nonce'], self.token(challenge, **{field:value}), self.raw)
            self.assertEqual(self.signed, [])
        for change in ('attempt', 'fork', 'head', 'pr', 'conclusion'):
            self.setUp(); event = copy.deepcopy(self.event); run = event['workflow_run']
            if change == 'attempt': run['run_attempt'] += 1
            if change == 'fork': run['head_repository']['id'] += 1
            if change == 'head': run['head_sha'] = '9' * 40
            if change == 'pr': run['pull_requests'][0]['number'] += 1
            if change == 'conclusion': run['conclusion'] = 'failure'
            raw = job_witness._canonical(event); self.event_sha = 'sha256:' + hashlib.sha256(raw).hexdigest()
            service = self.service(); challenge = service.challenge()
            with self.subTest(change=change), self.assertRaises(capture.ControllerEventDenied):
                service.sign(challenge['nonce'], self.token(challenge), raw)
            self.assertEqual(self.signed, [])

    def test_event_hash_job_and_external_authority_are_required(self):
        service = self.service(); challenge = service.challenge(); token = self.token(challenge)
        with self.assertRaises(capture.ControllerEventDenied): service.sign(challenge['nonce'], token, self.raw + b' ')
        self.assertEqual(self.signed, [])
        self.setUp(); self.job_data['run_attempt'] -= 1
        service = self.service(); challenge = service.challenge()
        with self.assertRaises(capture.ControllerEventDenied): service.sign(challenge['nonce'], self.token(challenge), self.raw)
        self.assertEqual(self.signed, [])
        self.setUp(); self.capture_result = False
        service = self.service(); challenge = service.challenge()
        with self.assertRaises(capture.ControllerEventDenied): service.sign(challenge['nonce'], self.token(challenge), self.raw)
        self.assertEqual(self.signed, [])

    def test_post_sign_failure_withholds_signature_and_quarantines_nonce(self):
        def graph(*_):
            self.captures.append(1)
            return len(self.captures) < 3
        service = self.service(verify_capture=graph); challenge = service.challenge(); token = self.token(challenge)
        with self.assertRaises(capture.ControllerEventDenied): service.sign(challenge['nonce'], token, self.raw)
        self.assertEqual(len(self.signed), 1)
        with self.assertRaises(capture.ControllerEventDenied): service.sign(challenge['nonce'], token, self.raw)
        with self.assertRaises(capture.ControllerEventDenied): service.challenge()

    def test_tampered_signature_digest_and_history_deny(self):
        service = self.service(); challenge = service.challenge(); envelope = service.sign(challenge['nonce'], self.token(challenge), self.raw)
        changed = copy.deepcopy(envelope); changed['payload']['projection']['candidate']['observer_attempt'] += 1
        for item, kwargs in ((changed, {}), (envelope, {'key_sha256':'0'*64}),
                             (envelope, {'controller_workflow_sha256':'0'*64})):
            with self.subTest(kwargs=kwargs), self.assertRaises(capture.ControllerEventDenied):
                self.verify_envelope(item, **kwargs)
        bad = capture.ControllerEventLinkVerifier(self.policy, self.observer, self.witness, self.event_sha,
            job_witness._canonical(envelope), self.oidc.public, key_sha256=self.oidc.key,
            controller_workflow_sha256=self.workflow_digest, verify_capture_history=lambda *_: False,
            openssl=self.oidc.openssl)
        bridge = self.link.bridge(verify_controller_event=bad)
        with mock.patch.object(candidate_fixtures, 'WORKFLOW', pr_fixtures.WORKFLOW):
            adapter, observation = self.link.association(bridge)
            with self.assertRaises(candidate.CandidateReadDenied):
                adapter(self.policy, observation, producer.evidence_digest(self.policy))

    def test_external_error_does_not_reveal_token(self):
        secret = 'synthetic-sensitive-value'
        def fail(*_): raise RuntimeError(secret)
        service = self.service(verify_capture=fail); challenge = service.challenge(); token = self.token(challenge)
        import traceback
        try: service.sign(challenge['nonce'], token, self.raw)
        except capture.ControllerEventDenied:
            text = traceback.format_exc(); self.assertNotIn(secret, text); self.assertNotIn(token, text)
        else: self.fail('capture failure should deny')

    def test_drift_during_capture_is_rejected_before_signing(self):
        def drift(*_):
            self.run['run_attempt'] += 1
            return True
        service = self.service(verify_capture=drift); challenge = service.challenge()
        with self.assertRaises(capture.ControllerEventDenied): service.sign(challenge['nonce'], self.token(challenge), self.raw)
        self.assertEqual(self.signed, [])

    def test_link_authority_cannot_change_key_or_callback(self):
        service = self.service(); challenge = service.challenge(); envelope = service.sign(challenge['nonce'], self.token(challenge), self.raw)
        holder = {}
        def history(*_):
            holder['verifier']._key_sha = '0' * 64
            return True
        verifier = capture.ControllerEventLinkVerifier(self.policy, self.observer, self.witness, self.event_sha,
            job_witness._canonical(envelope), self.oidc.public, key_sha256=self.oidc.key,
            controller_workflow_sha256=self.workflow_digest, verify_capture_history=history, openssl=self.oidc.openssl)
        holder['verifier'] = verifier
        bridge = self.link.bridge(verify_controller_event=verifier)
        with mock.patch.object(candidate_fixtures, 'WORKFLOW', pr_fixtures.WORKFLOW):
            adapter, observation = self.link.association(bridge)
            with self.assertRaises(candidate.CandidateReadDenied):
                adapter(self.policy, observation, producer.evidence_digest(self.policy))

if __name__ == '__main__': unittest.main()
