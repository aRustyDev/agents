from contextlib import contextmanager
from dataclasses import replace
import hashlib
import hmac
import json
import unittest

import test_shared_fixture_journal as fixture
import fixture_release_intake as intake
import graph_evidence
import policy
import shared_fixture_journal as shared


class TestFixtureIntake(unittest.TestCase):
    def setUp(self):
        self.fixture = fixture.SharedJournalTests()
        self.fixture.setUp()
        self.journal = self.fixture.journal
        self.principal = self.fixture.principal
        self.secret = b'fixture-webhook-secret'
        self.contents = b'reviewed fixture workflow'
        self.digest = hashlib.sha256(self.contents).hexdigest()
        owner, repo = 'owner', 'disposable-fixture'
        workflow = '.github/workflows/test.yml'
        installation_id = fixture.POLICY.installation_id
        self.config = policy.Config(owner, repo, 101, installation_id, 'main', 'release', 23, 'OPT_IN',
                                    (policy.WorkflowRule(5, workflow, 'push', 'bootstrap'),))
        self.cfg = graph_evidence.GraphConfig(101, 5, f'{owner}/{repo}/{workflow}@refs/heads/main',
            workflow, 'refs/heads/main', 'push', 'https://example.invalid', 'preflight',
            (self.digest,), ('preflight', 'release'))
        self.claims = {'iss': 'https://token.actions.githubusercontent.com', 'aud': self.cfg.audience,
            'repository_id': '101', 'run_id': '12', 'run_attempt': '1', 'event_name': 'push',
            'workflow_ref': self.cfg.workflow_ref, 'ref': self.cfg.default_ref, 'ref_type': 'branch',
            'sha': 'a' * 40, 'workflow_sha': 'b' * 40, 'check_run_id': '11', 'iat': 90, 'exp': 110}
        self.body = json.dumps({'action': 'requested', 'environment': 'release',
            'repository': {'id': 101, 'full_name': f'{owner}/{repo}'}, 'installation': {'id': installation_id},
            'deployment': {'id': 13}, 'sha': 'a' * 40, 'ref': self.cfg.default_ref, 'event': 'push',
            'deployment_callback_url': f'https://api.github.com/repos/{owner}/{repo}/actions/runs/12/deployment_protection_rule'}).encode()
        self.signature = 'sha256=' + hmac.new(self.secret, self.body, hashlib.sha256).hexdigest()
        self.delivery = '12345678-1234-1234-1234-123456789abc'
        self.proof_calls = 0
        self.reader_calls = 0
        self.attempt = 1
        self.service = intake.FixtureIntake(self.journal, self.principal, self.config, self.cfg,
            self.secret, verify_webhook_attempt=self.verify, open_graph_reader=self.reader,
            oidc=self.oidc, clock=lambda: 100)

    def oidc(self, token, issuer, audience):
        if token != 'synthetic-oidc-token':
            raise ValueError('signature')
        return self.claims.copy()

    def verify(self, expected):
        self.proof_calls += 1
        return replace(expected, attempt=self.attempt)

    @contextmanager
    def reader(self, reservation):
        self.reader_calls += 1
        state = self.fixture.make().status(self.principal)
        self.assertEqual(state['reservation']['request_id'], reservation.operation_id)
        yield self

    def list_jobs(self, run_id, attempt):
        job = {'id': 10, 'run_id': run_id, 'run_attempt': attempt, 'name': 'preflight', 'head_sha': 'a' * 40,
               'check_run_url': 'https://api.github.com/repos/owner/disposable-fixture/check-runs/11'}
        return graph_evidence.JobListing(run_id, attempt, 1, (job,), True)

    def read_workflow(self, path, sha):
        self.assertEqual((path, sha), (self.cfg.workflow_path, 'b' * 40))
        return self.contents

    def webhook(self, *, delivery=None, signature=None):
        return self.service.webhook(delivery or self.delivery, self.body, signature or self.signature,
                                    'deployment_protection_rule')

    def preflight(self):
        return self.service.preflight('synthetic-oidc-token', fixture.OPERATION)

    def test_both_arrival_orders_share_run_record(self):
        for webhook_first in (True, False):
            with self.subTest(webhook_first=webhook_first):
                self.setUp()
                if webhook_first:
                    self.webhook()
                self.preflight()
                if not webhook_first:
                    self.webhook()
                run, = self.fixture.make()._shared_state()[4].runs
                self.assertEqual((run.key.run_id, run.key.attempt, run.identity.graph_digest),
                                 (12, 1, self.digest))
                self.assertEqual(run.webhooks[0].deployment_id, 13)
                self.assertNotIn(b'synthetic-oidc-token', b''.join(self.fixture.client.entries))
                self.assertNotIn(self.body, b''.join(self.fixture.client.entries))

    def test_bad_signature_or_attempt_proof_cannot_enqueue(self):
        with self.assertRaises(intake.IntakeError):
            self.webhook(signature='sha256=' + '0' * 64)
        self.assertEqual(self.proof_calls, 0)
        self.attempt = 2
        with self.assertRaises(intake.IntakeError):
            self.webhook()
        self.assertEqual(self.journal.status(self.principal)['revision'], 1)

    def test_exact_delivery_duplicate_and_signed_body_with_different_id(self):
        self.assertEqual(self.webhook(), 2)
        self.assertEqual(self.webhook(), 2)
        with self.assertRaises(intake.IntakeError):
            self.webhook(delivery='22345678-1234-1234-1234-123456789abc')
        self.assertEqual(self.journal.status(self.principal)['revision'], 2)

    def test_bad_preflight_does_not_reserve_or_open_reader(self):
        self.claims['run_attempt'] = '2'
        with self.assertRaises(intake.IntakeError):
            self.preflight()
        self.assertEqual(self.reader_calls, 0)
        self.assertEqual(self.journal.status(self.principal)['revision'], 1)

    def test_configuration_must_pin_same_environment_and_installation(self):
        for kwargs in ({'environment_name': 'other'}, {'installation_id': 19},
                       {'opt_in_name': 'OTHER'}, {'repo': 'other'}):
            with self.subTest(kwargs=kwargs), self.assertRaises(intake.IntakeError):
                intake.FixtureIntake(self.journal, self.principal, replace(self.config, **kwargs),
                    self.cfg, self.secret, verify_webhook_attempt=self.verify, open_graph_reader=self.reader)
        self.assertEqual(self.journal.status(self.principal)['revision'], 1)

    def test_signed_webhook_cannot_replay_under_changed_environment(self):
        self.webhook()
        changed = shared.SharedFixtureJournal(self.fixture.store,
            repository=replace(fixture.REPOSITORY, environment='staging'), apps=fixture.APPS,
            origin=fixture.ORIGIN, allowed_origins=frozenset({fixture.ORIGIN}), repository_id=101,
            incarnation=fixture.INCARNATION, readers=frozenset({fixture.ROLE}), reservers=frozenset({fixture.ROLE}))
        service = intake.FixtureIntake(changed, self.principal, replace(self.config, environment_name='staging'),
            self.cfg, self.secret, verify_webhook_attempt=self.verify, open_graph_reader=self.reader,
            oidc=self.oidc, clock=lambda: 100)
        changed_body = self.body.replace(b'"environment": "release"', b'"environment": "staging"')
        signature = 'sha256=' + hmac.new(self.secret, changed_body, hashlib.sha256).hexdigest()
        with self.assertRaises(intake.IntakeError):
            service.webhook(self.delivery, changed_body, signature, 'deployment_protection_rule')
        self.assertEqual(len(self.fixture.client.entries), 2)

    def test_graph_failure_preserves_reservation_without_identity(self):
        self.contents = b'changed bytes'
        with self.assertRaises(intake.IntakeError):
            self.preflight()
        state = self.fixture.make()._shared_state()
        self.assertIsNotNone(state[2])
        self.assertIsNone(state[4].runs[0].identity)


if __name__ == '__main__':
    unittest.main()
