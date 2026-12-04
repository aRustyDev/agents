import copy
from dataclasses import replace
import hashlib
from pathlib import Path
import sys
import traceback
import unittest

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'assets/release'))
import github_attempt_reader as shared
import github_pr_observer_reader as reader
import pr_observer_completed as completed
import pr_observer_witness as witness
import test_github_pr_observer_reader as reader_fixtures
import test_pr_observer_witness as witness_fixtures


class CompletedPRObserverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        witness_fixtures.PRObserverWitnessTests.setUpClass()

    @classmethod
    def tearDownClass(cls):
        witness_fixtures.PRObserverWitnessTests.tearDownClass()

    def setUp(self):
        self.p = witness_fixtures.PRObserverWitnessTests(
            'test_signed_pr_job_and_projection_round_trip_with_one_time_challenge')
        self.p.setUp()
        e = replace(self.p.f.e, workflow_sha256=hashlib.sha256(reader_fixtures.WORKFLOW).hexdigest())
        self.p.f.e = replace(e, binding_digest=witness.projection_digest(e))
        self.p.f.workflow = reader_fixtures.WORKFLOW
        self.p.service = self.p.make_service()
        challenge, token = self.p.start()
        self.envelope = self.p.service.sign(challenge['nonce'], token)
        self.e = self.p.f.e
        self.graph_calls, self.history_calls = [], []

    def make_reader(self, *, count=2, change=None, state='completed_success'):
        def mutate(path, query, value, transport):
            if '/actions/runs/' in path and not path.endswith('/jobs'):
                value['status'], value['conclusion'] = 'completed', 'success'
            if path.endswith('/jobs'):
                for job in value['jobs']:
                    job['status'], job['conclusion'] = 'completed', 'success'
            if change:
                value = change(path, query, value, transport)
            return value
        transport = reader_fixtures.Transport(self.e, count=count, mutate=mutate)
        credential = shared.ReadCredential(reader_fixtures.TOKEN, 101, 102, 1000)
        instance = reader.GitHubPRObserverReader(self.e, credential, verify_credential=lambda *_: True,
            clock=lambda: self.p.f.now, transport=transport, state=state)
        return instance, transport

    def graph(self, expected, observation, digest):
        self.graph_calls.append((expected, observation, digest))
        return expected == self.e and digest == self.e.binding_digest

    def history(self, expected, raw, observation):
        self.history_calls.append((expected, raw, observation))
        return expected == self.e and type(raw) is bytes

    def verify(self, instance, **overrides):
        kwargs = dict(key_sha256=self.p.key, reader=instance, verify_event_graph=self.graph,
                      verify_history=self.history, openssl=self.p.openssl)
        kwargs.update(overrides)
        return completed.verify_completed(self.envelope, self.e, self.p.public, **kwargs)

    def test_signed_witness_requires_completed_full_attempt_and_independent_history(self):
        instance, transport = self.make_reader(count=101)
        self.assertTrue(self.verify(instance))
        self.assertEqual((len(self.graph_calls), len(self.history_calls)), (2, 2))
        self.assertTrue(all(b'fixture' in entry[1] for entry in self.history_calls))
        self.assertGreaterEqual(transport.pr_reads, 4)
        self.assertTrue(all(entry[1][2].total_count == 101 for entry in self.graph_calls))

    def test_signature_and_required_controls_fail_closed(self):
        instance, _ = self.make_reader()
        with self.assertRaises(completed.CompletedObserverDenied): self.verify(instance, key_sha256='0' * 64)
        self.envelope['payload']['issued_at'] += 1
        with self.assertRaises(completed.CompletedObserverDenied): self.verify(instance)
        self.setUp(); instance, _ = self.make_reader()
        for kwargs in ({'verify_event_graph': None}, {'verify_history': None},
                       {'verify_event_graph': lambda *_: False}, {'verify_history': lambda *_: False}):
            with self.subTest(kwargs=kwargs), self.assertRaises(completed.CompletedObserverDenied):
                self.verify(instance, **kwargs)
        wrong, _ = self.make_reader(state='in_progress')
        with self.assertRaises(completed.CompletedObserverDenied): self.verify(wrong)

    def test_unbounded_or_type_confused_envelope_denies(self):
        instance, _ = self.make_reader()
        for field, value in (('signature', 'x' * 200000), ('extra', 'x' * 200000)):
            original = copy.deepcopy(self.envelope)
            self.envelope[field] = value
            with self.subTest(field=field), self.assertRaises(completed.CompletedObserverDenied):
                self.verify(instance)
            self.envelope = original
        self.envelope['payload']['identity']['attempt'] = True
        with self.assertRaises(completed.CompletedObserverDenied): self.verify(instance)

    def test_failed_skipped_and_mixed_attempt_siblings_deny(self):
        for cause in ('failed-run', 'skipped-job', 'failed-sibling', 'old-sibling', 'running-sibling',
                      'wrong-job', 'wrong-head', 'missing-jobs', 'not-latest'):
            def change(path, query, value, _):
                if cause == 'failed-run' and '/actions/runs/' in path and not path.endswith('/jobs'):
                    value['conclusion'] = 'failure'
                if cause == 'not-latest' and path.endswith('/actions/runs/14'):
                    value['run_attempt'] += 1
                if path.endswith('/jobs') and value['jobs']:
                    if cause == 'skipped-job': value['jobs'][0]['conclusion'] = 'skipped'
                    if cause == 'failed-sibling': value['jobs'][-1]['conclusion'] = 'failure'
                    if cause == 'old-sibling': value['jobs'][-1]['run_attempt'] -= 1
                    if cause == 'running-sibling': value['jobs'][-1]['status'] = 'in_progress'
                    if cause == 'wrong-job': value['jobs'][0]['check_run_url'] += '9'
                    if cause == 'wrong-head': value['jobs'][-1]['head_sha'] = 'f' * 40
                    if cause == 'missing-jobs': value['total_count'] += 1
                return value
            instance, _ = self.make_reader(change=change)
            with self.subTest(cause=cause), self.assertRaises(completed.CompletedObserverDenied):
                self.verify(instance)

    def test_head_fork_retarget_scope_and_workflow_changes_deny(self):
        for cause in ('stale', 'fork', 'retarget', 'closed', 'scope', 'workflow'):
            def change(path, query, value, _):
                if path.endswith('/pulls/7'):
                    if cause == 'stale': value['head']['sha'] = '9' * 40
                    if cause == 'fork': value['head']['repo']['id'] = 101
                    if cause == 'retarget': value['base']['ref'] = 'other'
                    if cause == 'closed': value['state'] = 'closed'
                if cause == 'scope' and path == '/installation/repositories': value['total_count'] = 2
                if cause == 'workflow' and '/contents/' in path: value['size'] += 1
                return value
            instance, _ = self.make_reader(change=change)
            with self.subTest(cause=cause), self.assertRaises(completed.CompletedObserverDenied):
                self.verify(instance)

    def test_second_observation_history_or_pin_drift_deny(self):
        instance, _ = self.make_reader()
        calls = []
        def historical_drift(*_):
            calls.append(1)
            return len(calls) == 1
        with self.assertRaises(completed.CompletedObserverDenied):
            self.verify(instance, verify_history=historical_drift)
        self.assertEqual(len(calls), 2)
        instance, _ = self.make_reader()
        def mutate(expected, *_):
            object.__setattr__(expected, 'head_sha', '9' * 40)
            return True
        with self.assertRaises(completed.CompletedObserverDenied):
            self.verify(instance, verify_event_graph=mutate)
        instance, _ = self.make_reader()
        def mutate_envelope(*_):
            self.envelope['payload']['issued_at'] += 1
            return True
        with self.assertRaises(completed.CompletedObserverDenied):
            self.verify(instance, verify_history=mutate_envelope)

    def test_final_read_catches_pr_change_during_history_control(self):
        instance, transport = self.make_reader()
        calls = []
        prior = transport.mutate
        def history(*_):
            calls.append(1)
            if len(calls) == 2:
                def stale(path, query, value, current):
                    value = prior(path, query, value, current)
                    if path.endswith('/pulls/7'):
                        value['head']['sha'] = '9' * 40
                    return value
                transport.mutate = stale
            return True
        with self.assertRaises(completed.CompletedObserverDenied):
            self.verify(instance, verify_history=history)
        self.assertEqual(len(calls), 2)

    def test_control_error_does_not_expose_secret_in_traceback(self):
        instance, _ = self.make_reader()
        def sensitive(*_): raise ValueError('fixture-secret-value')
        try:
            self.verify(instance, verify_history=sensitive)
        except completed.CompletedObserverDenied as error:
            self.assertNotIn('fixture-secret-value', ''.join(traceback.format_exception(type(error), error, error.__traceback__)))
        else:
            self.fail('sensitive error must deny')


if __name__ == '__main__': unittest.main()
