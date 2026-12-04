from dataclasses import replace
import base64
import json
import unittest

import test_fixture_release_intake as intake_fixture
import test_shared_fixture_journal as fixture
import experimental_repository_reservation as reservations
import fixture_effect_broker as broker
import fixture_runtime as runtime


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.source = intake_fixture.TestFixtureIntake()
        self.source.setUp()
        self.journal = self.source.journal
        self.role = self.source.principal
        self.requests = []
        self.lost = False
        self.value = 'false'
        self.check_pending = lambda expected: expected
        self.service = self.make_runtime()

    def make_runtime(self, *, drop_opt_in_response_for_operation=None):
        effect_broker = broker.FixtureEffectBroker(fixture.REPOSITORY, fixture.APPS,
            self.journal, transport=self, drop_opt_in_response_for_operation=drop_opt_in_response_for_operation)
        source = self.source
        return runtime.FixtureRuntime(self.journal, effect_broker,
            intake_principal=self.role, policy_config=source.config,
            graph_config=source.cfg, webhook_secret=source.secret,
            operators=frozenset({fixture.ROLE}), app_jwt=lambda app: 'synthetic-app-jwt',
            verify_webhook_attempt=source.verify, oidc=source.oidc, clock=lambda: 100,
            verify_pending=lambda expected: self.check_pending(expected))

    def request(self, request, credential):
        self.requests.append((request.method, request.path, request.body))
        if request.status == 201:
            permissions = json.loads(request.body)['permissions']
            return 201, json.dumps({'token': 'fixture-only-token',
                'repositories': [{'id': 101}], 'permissions': {**permissions, 'metadata': 'read'}}).encode()
        if request.method == 'GET':
            if request.path.endswith('/actions/variables/OPT_IN'):
                data = {'name': 'OPT_IN', 'value': self.value}
            elif '/jobs' in request.path:
                preflight, = self.source.list_jobs(12, 1).jobs
                waiting = {**preflight, 'id': 14, 'name': 'release',
                           'check_run_url': preflight['check_run_url'].rsplit('/', 1)[0] + '/15',
                           'status': 'waiting', 'conclusion': None}
                data = {'jobs': [{**preflight, 'status': 'completed', 'conclusion': 'success'}, waiting],
                        'total_count': 2}
            elif '/contents/' in request.path:
                data = {'type': 'file', 'path': self.source.cfg.workflow_path, 'encoding': 'base64',
                        'size': len(self.source.contents),
                        'content': base64.b64encode(self.source.contents).decode('ascii')}
            else:
                data = {'id': 101, 'full_name': 'owner/disposable-fixture'}
            return 200, json.dumps(data).encode()
        if request.method == 'PATCH':
            self.value = json.loads(request.body)['value']
        if self.lost and (request.method == 'PATCH' or request.path.endswith('/deployment_protection_rule')):
            raise TimeoutError('Transport lost the response')
        return 204, b''

    def prepare_rejection(self):
        self.service.intake.preflight('synthetic-oidc-token', fixture.OPERATION)
        self.service.intake.webhook(self.source.delivery, self.source.body,
                                    self.source.signature, 'deployment_protection_rule')
        _, _, _, state, _ = self.journal._effect_state()
        self.assertEqual({effect.kind for phase, effect in state.values() if phase == 'effect_observed'
                          and effect.app.role == 'graph_reader'}, {'token_mint', 'token_revoke'})

    def rejection_requests(self):
        return [request for request in self.requests if request[1].endswith('/deployment_protection_rule')]

    def test_exact_bound_rejection_is_one_shot(self):
        self.prepare_rejection()
        _, observed = self.service.reject(self.role, fixture.OPERATION, self.source.delivery)
        self.assertEqual((observed.run_id, observed.attempt, observed.deployment_id, observed.protected_job_id),
                         (12, 1, 13, 14))
        request, = self.rejection_requests()
        self.assertEqual(json.loads(request[2]), {'environment_name': 'release', 'state': 'rejected'})
        with self.assertRaises(runtime.FixtureRuntimeError):
            self.make_runtime().reject(self.role, fixture.OPERATION, self.source.delivery)
        self.assertEqual(len(self.rejection_requests()), 1)

    def test_pending_observer_must_match_exact_typed_attempt(self):
        self.prepare_rejection()
        self.check_pending = lambda expected: replace(expected, attempt=True)
        with self.assertRaises(runtime.FixtureRuntimeError):
            self.service.reject(self.role, fixture.OPERATION, self.source.delivery)
        self.assertFalse(self.rejection_requests())
        self.assertIsNotNone(self.journal.status(self.role)['reservation'])

    def test_lost_rejection_response_keeps_writer_blocked_after_restart(self):
        self.prepare_rejection()
        self.lost = True
        with self.assertRaises(runtime.FixtureRuntimeError):
            self.service.reject(self.role, fixture.OPERATION, self.source.delivery)
        reopened = self.source.fixture.make()
        revision, _, _, _, unresolved = reopened._effect_state()
        self.assertIsNotNone(unresolved)
        self.journal = reopened
        with self.assertRaises(runtime.FixtureRuntimeError):
            self.make_runtime().set_opt_in(self.role, reservations.ReserveRequest('different_12345678', revision), True)
        self.assertEqual(len(self.rejection_requests()), 1)
        self.assertFalse(any(method == 'PATCH' for method, _, _ in self.requests))

    def test_writer_checks_role_and_uses_same_reservation(self):
        self.service = self.make_runtime(drop_opt_in_response_for_operation='another_operation_12345')
        request = reservations.ReserveRequest(fixture.OPERATION, 1)
        with self.assertRaises(runtime.FixtureRuntimeError):
            self.service.set_opt_in(reservations.Principal('unauthorized'), request, True)
        self.assertEqual(self.requests, [])
        scope, observation = self.service.set_opt_in(self.role, request, True)
        self.assertEqual((observation.previous, observation.current), ('false', 'true'))
        self.assertEqual(self.journal.status(self.role)['reservation']['request_id'], scope.operation_id)

    def test_qualification_discards_only_the_selected_writer_reply(self):
        self.service = self.make_runtime(drop_opt_in_response_for_operation=fixture.OPERATION)
        with self.assertRaises(runtime.FixtureRuntimeError):
            self.service.set_opt_in(self.role, reservations.ReserveRequest(fixture.OPERATION, 1), True)
        self.assertEqual(self.value, 'true')
        self.journal = self.source.fixture.make()
        revision, _, held, state, unresolved = self.journal._effect_state()
        self.assertEqual(held['request_id'], fixture.OPERATION)
        self.assertEqual(state[unresolved][0], 'effect_started')
        self.assertEqual(state[unresolved][1].kind, 'variable_patch')
        with self.assertRaises(runtime.FixtureRuntimeError):
            self.make_runtime().set_opt_in(self.role, reservations.ReserveRequest('another_operation_12345', revision), False)
        self.assertEqual(len([request for request in self.requests if request[0] == 'PATCH']), 1)


if __name__ == '__main__':
    unittest.main()
