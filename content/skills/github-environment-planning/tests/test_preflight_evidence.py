import contextlib
import dataclasses
import io
import sys
import threading
import unittest
from unittest import mock
from types import SimpleNamespace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / 'assets/release-protection'))
import test_graph_evidence
import graph_evidence
import preflight_evidence


class PreflightTests(unittest.TestCase):
    def setUp(self):
        self.fixture = test_graph_evidence.GraphEvidenceTests()
        self.fixture.setUp()
        self.fixture.cfg = preflight_evidence.graph_evidence.GraphConfig(**dataclasses.asdict(self.fixture.cfg))
        self.fixture.listing = preflight_evidence.graph_evidence.JobListing(**dataclasses.asdict(self.fixture.listing))
        self.fixture.listing = dataclasses.replace(self.fixture.listing, jobs=tuple(self.fixture.listing.jobs))
        self.now = 100
        self.evidence = preflight_evidence.PreflightEvidence(
            self.fixture.cfg, self.fixture.validate, lambda: contextlib.nullcontext(self.fixture), clock=lambda: self.now, capacity=1)
        # Graph fixture methods already provide authenticated job and file reads.
        self.fixture.list_jobs = self.fixture.list_jobs
        self.fixture.read_workflow = self.fixture.read
        self.delegations = []
        def webhook(environ, start_response):
            self.delegations.append(environ['PATH_INFO'])
            start_response('202 Accepted', [])
            return [b'webhook']
        self.ingress = preflight_evidence.PreflightIngress(webhook, self.evidence)

    def request(self, payload=b'authenticated-token', **overrides):
        env = {'PATH_INFO': '/preflight', 'REQUEST_METHOD': 'POST', 'wsgi.url_scheme': 'https',
               'CONTENT_TYPE': 'text/plain', 'CONTENT_LENGTH': str(len(payload)),
               'QUERY_STRING': '', 'wsgi.input': io.BytesIO(payload)}
        env.update(overrides)
        status = []
        result = self.ingress(env, lambda value, headers: status.append((value, headers)))
        return status[0][0], b''.join(result)

    def test_verified_ingress_then_matching_exact_snapshot(self):
        self.assertEqual(self.request()[0], '202 Accepted')
        self.assertTrue(self.evidence.matches(self.fixture.snapshot))
        self.assertEqual(self.request()[0], '202 Accepted')
        for key, value in [('run_id', 43), ('attempt', 2), ('sha', 'c' * 40),
                           ('workflow_id', 8), ('event', 'workflow_run'), ('ref', 'refs/tags/main')]:
            with self.subTest(key=key):
                self.assertFalse(self.evidence.matches({**self.fixture.snapshot, key: value}))
        self.assertFalse(any('authenticated-token' in repr(v) for v in self.evidence._records.values()))

    def test_reader_cleanup_failure_never_retains_or_pins_evidence(self):
        @contextlib.contextmanager
        def uncertain_reader():
            yield self.fixture
            raise RuntimeError('ambiguous revocation')

        self.evidence.reader_factory = uncertain_reader
        self.assertFalse(self.evidence.submit('authenticated-token'))
        self.assertEqual(self.evidence._records, {})
        # This component has no durable/shared quarantine: a later request can
        # succeed, so an independently enforced operator control is mandatory.
        self.evidence.reader_factory = lambda: contextlib.nullcontext(self.fixture)
        self.assertTrue(self.evidence.submit('authenticated-token'))
        self.evidence.reader_factory = uncertain_reader
        self.assertFalse(self.evidence.matches(self.fixture.snapshot))
        record = next(iter(self.evidence._records.values()))
        self.assertIsNone(record.protected_job_id)
        self.assertIsNone(record.protected_check_run_id)

    def test_unmanaged_reader_is_rejected(self):
        self.evidence.reader_factory = lambda: self.fixture
        self.assertFalse(self.evidence.submit('authenticated-token'))
        self.assertEqual(self.evidence._records, {})

    def test_expiry_restart_and_replay_cannot_extend(self):
        self.assertTrue(self.evidence.submit('authenticated-token'))
        self.fixture.claims['exp'] = 120
        self.assertFalse(self.evidence.submit('authenticated-token'))
        self.now = 110
        self.assertFalse(self.evidence.matches(self.fixture.snapshot))
        self.now = 100
        restarted = preflight_evidence.PreflightEvidence(self.fixture.cfg, self.fixture.validate,
                                                        lambda: contextlib.nullcontext(self.fixture), clock=lambda: self.now)
        self.assertFalse(restarted.matches(self.fixture.snapshot))

    def test_expiry_is_rechecked_after_waiting_for_store_lock(self):
        class AdvancingLock:
            def __init__(self, parent):
                self.parent = parent
            def __enter__(self):
                self.parent.now = 110
            def __exit__(self, *args):
                return False
        self.evidence._lock = AdvancingLock(self)
        self.assertFalse(self.evidence.submit('authenticated-token'))
        self.assertFalse(self.evidence._records)
        self.now = 100
        import threading
        self.evidence._lock = threading.Lock()
        self.assertTrue(self.evidence.submit('authenticated-token'))
        self.evidence._lock = AdvancingLock(self)
        self.assertFalse(self.evidence.matches(self.fixture.snapshot))
        self.assertFalse(self.evidence._records)

    def test_malformed_and_untrusted_tokens_never_store_evidence(self):
        for token in ('forged-token', '', None, 'x' * 32769):
            with self.subTest(token_type=type(token).__name__):
                self.assertFalse(self.evidence.submit(token))
        self.fixture.contents += b'bad'
        self.assertFalse(self.evidence.submit('authenticated-token'))
        self.assertFalse(self.evidence.matches(self.fixture.snapshot))

    def test_incomplete_jobs_and_conflicting_record_fail_closed(self):
        self.fixture.listing = preflight_evidence.graph_evidence.JobListing(42, 1, 2, self.fixture.jobs, False)
        self.assertFalse(self.evidence.submit('authenticated-token'))
        self.fixture.listing = preflight_evidence.graph_evidence.JobListing(42, 1, 2, self.fixture.jobs, True)
        self.assertTrue(self.evidence.submit('authenticated-token'))
        self.fixture.claims['sha'] = 'c' * 40
        self.assertFalse(self.evidence.submit('authenticated-token'))

    def test_bad_requests_and_webhook_delegation(self):
        for options in ({'REQUEST_METHOD': 'GET'}, {'wsgi.url_scheme': 'http'},
                        {'QUERY_STRING': 'token=x'}, {'CONTENT_TYPE': 'application/json'},
                        {'CONTENT_LENGTH': '32769'}, {'CONTENT_LENGTH': '100'}, {'CONTENT_LENGTH': 'invalid'}):
            with self.subTest(options=options):
                self.assertEqual(self.request(**options)[0], '400 Bad Request')
        self.assertEqual(self.request(b'forged-token')[0], '403 Forbidden')
        status, body = self.request(PATH_INFO='/webhook')
        self.assertEqual((status, body, self.delegations), ('202 Accepted', b'webhook', ['/webhook']))

    def test_preflight_subset_requires_all_expected_jobs_at_match(self):
        self.fixture.listing = preflight_evidence.graph_evidence.JobListing(42, 1, 1, (self.fixture.jobs[0],), True)
        self.assertTrue(self.evidence.submit('authenticated-token'))
        self.assertFalse(self.evidence.matches(self.fixture.snapshot))
        self.fixture.listing = preflight_evidence.graph_evidence.JobListing(42, 1, 2, self.fixture.jobs, True)
        self.assertTrue(self.evidence.matches(self.fixture.snapshot))

    def test_job_sha_is_checked_at_ingress_and_every_authorization(self):
        original = self.fixture.jobs
        for index in (0, 1):
            for sha in ('b' * 40, 'A' * 40, 'short', None):
                jobs = list(original)
                jobs[index] = {**jobs[index], 'head_sha': sha}
                self.fixture.listing = preflight_evidence.graph_evidence.JobListing(42, 1, 2, tuple(jobs), True)
                with self.subTest(phase='ingress', index=index, sha=sha):
                    self.assertFalse(self.evidence.submit('authenticated-token'))
            jobs = list(original)
            jobs[index] = {k: v for k, v in jobs[index].items() if k != 'head_sha'}
            self.fixture.listing = preflight_evidence.graph_evidence.JobListing(42, 1, 2, tuple(jobs), True)
            with self.subTest(phase='ingress', index=index, sha='absent'):
                self.assertFalse(self.evidence.submit('authenticated-token'))
        self.fixture.listing = preflight_evidence.graph_evidence.JobListing(42, 1, 2, original, True)
        self.assertTrue(self.evidence.submit('authenticated-token'))
        self.assertTrue(self.evidence.matches(self.fixture.snapshot))
        for index in (0, 1):
            for sha in ('b' * 40, 'A' * 40, 'short', None):
                jobs = list(original)
                jobs[index] = {**jobs[index], 'head_sha': sha}
                self.fixture.listing = preflight_evidence.graph_evidence.JobListing(42, 1, 2, tuple(jobs), True)
                with self.subTest(phase='authorization', index=index, sha=sha):
                    self.assertFalse(self.evidence.matches(self.fixture.snapshot))
            jobs = list(original)
            jobs[index] = {k: v for k, v in jobs[index].items() if k != 'head_sha'}
            self.fixture.listing = preflight_evidence.graph_evidence.JobListing(42, 1, 2, tuple(jobs), True)
            with self.subTest(phase='authorization', index=index, sha='absent'):
                self.assertFalse(self.evidence.matches(self.fixture.snapshot))
        self.fixture.listing = preflight_evidence.graph_evidence.JobListing(42, 1, 2, original, True)
        self.assertTrue(self.evidence.matches(self.fixture.snapshot))

    def test_authorization_requires_completed_preflight_and_waiting_protected_job(self):
        # The uploader is still running at ingress; no completion is required yet.
        ingress = ({**self.fixture.jobs[0], 'status': 'in_progress', 'conclusion': None},)
        self.fixture.listing = preflight_evidence.graph_evidence.JobListing(42, 1, 1, ingress, True)
        self.assertTrue(self.evidence.submit('authenticated-token'))
        good = self.fixture.jobs
        cases = [({**good[0], 'status': 'in_progress', 'conclusion': None}, good[1]),
                 ({**good[0], 'status': 'completed', 'conclusion': 'failure'}, good[1]),
                 ({k: v for k, v in good[0].items() if k != 'status'}, good[1]),
                 ({k: v for k, v in good[0].items() if k != 'conclusion'}, good[1]),
                 (good[0], {**good[1], 'status': 'completed', 'conclusion': 'success'}),
                 (good[0], {**good[1], 'status': 'in_progress'}),
                 (good[0], {**good[1], 'conclusion': 'cancelled'}),
                 (good[0], {k: v for k, v in good[1].items() if k != 'status'}),
                 (good[0], {k: v for k, v in good[1].items() if k != 'conclusion'})]
        for jobs in cases:
            with self.subTest(jobs=jobs):
                self.fixture.listing = preflight_evidence.graph_evidence.JobListing(42, 1, 2, jobs, True)
                self.assertFalse(self.evidence.matches(self.fixture.snapshot))
        self.fixture.listing = preflight_evidence.graph_evidence.JobListing(42, 1, 2, good, True)
        self.assertTrue(self.evidence.matches(self.fixture.snapshot))
        self.fixture.listing = preflight_evidence.graph_evidence.JobListing(42, 1, 2, cases[4], True)
        self.assertFalse(self.evidence.matches(self.fixture.snapshot))

    def test_extra_or_replaced_jobs_and_read_failures_deny_cached_evidence(self):
        self.assertTrue(self.evidence.submit('authenticated-token'))
        self.assertTrue(self.evidence.matches(self.fixture.snapshot))
        original = self.fixture.listing
        extra = {'id': 7, 'run_id': 42, 'run_attempt': 1, 'name': 'release (matrix)'}
        self.fixture.listing = preflight_evidence.graph_evidence.JobListing(42, 1, 3, self.fixture.jobs + (extra,), True)
        self.assertFalse(self.evidence.matches(self.fixture.snapshot))
        replaced = ({**self.fixture.jobs[0], 'id': 8}, self.fixture.jobs[1])
        self.fixture.listing = preflight_evidence.graph_evidence.JobListing(42, 1, 2, replaced, True)
        self.assertFalse(self.evidence.matches(self.fixture.snapshot))
        self.fixture.listing = dataclasses.replace(original, complete=False)
        self.assertFalse(self.evidence.matches(self.fixture.snapshot))
        self.evidence.reader_factory = lambda: (_ for _ in ()).throw(OSError('unavailable'))
        self.assertFalse(self.evidence.matches(self.fixture.snapshot))

    def test_separate_signed_check_run_and_listed_job_ids_are_both_pinned(self):
        original = self.fixture.jobs
        separate = ({**original[0], 'id': 42001}, original[1])
        self.fixture.listing = preflight_evidence.graph_evidence.JobListing(42, 1, 2, separate, True)
        self.assertTrue(self.evidence.submit('authenticated-token'))
        self.assertTrue(self.evidence.matches(self.fixture.snapshot))
        replaced = ({**separate[0], 'id': 42002}, separate[1])
        self.fixture.listing = preflight_evidence.graph_evidence.JobListing(42, 1, 2, replaced, True)
        self.assertFalse(self.evidence.matches(self.fixture.snapshot))
        self.assertFalse(self.evidence.submit('authenticated-token'))
        self.fixture.listing = preflight_evidence.graph_evidence.JobListing(42, 1, 2, separate, True)
        self.assertTrue(self.evidence.matches(self.fixture.snapshot))

    def test_protected_job_id_is_pinned_and_token_replay_stays_idempotent(self):
        self.assertTrue(self.evidence.submit('authenticated-token'))
        self.assertTrue(self.evidence.matches(self.fixture.snapshot))
        self.assertTrue(self.evidence.submit('authenticated-token'))
        self.assertTrue(self.evidence.matches(self.fixture.snapshot))
        replaced = (self.fixture.jobs[0], {**self.fixture.jobs[1], 'id': 9})
        self.fixture.listing = preflight_evidence.graph_evidence.JobListing(42, 1, 2, replaced, True)
        self.assertFalse(self.evidence.matches(self.fixture.snapshot))
        self.assertTrue(self.evidence.submit('authenticated-token'))
        self.assertFalse(self.evidence.matches(self.fixture.snapshot))

    def test_protected_check_run_url_cannot_change_for_the_same_job_id(self):
        self.assertTrue(self.evidence.submit('authenticated-token'))
        self.assertTrue(self.evidence.matches(self.fixture.snapshot))
        changed = (self.fixture.jobs[0], {**self.fixture.jobs[1],
                   'check_run_url': 'https://api.github.com/repos/acme/project/check-runs/99'})
        self.fixture.listing = preflight_evidence.graph_evidence.JobListing(42, 1, 2, changed, True)
        self.assertFalse(self.evidence.matches(self.fixture.snapshot))

    def test_restart_loses_job_pin_if_same_evidence_is_resubmitted(self):
        # Counterexample for the in-memory evidence component alone: restart
        # loses the first pin. A separate durable queue reservation might block
        # the wider flow, but it must not be assumed to restore this pin.
        self.assertTrue(self.evidence.submit('authenticated-token'))
        self.assertTrue(self.evidence.matches(self.fixture.snapshot))
        changed = (self.fixture.jobs[0], {**self.fixture.jobs[1], 'id': 9})
        self.fixture.listing = preflight_evidence.graph_evidence.JobListing(42, 1, 2, changed, True)
        self.assertFalse(self.evidence.matches(self.fixture.snapshot))
        restarted = preflight_evidence.PreflightEvidence(self.fixture.cfg, self.fixture.validate,
                                                         lambda: contextlib.nullcontext(self.fixture), clock=lambda: self.now)
        self.assertTrue(restarted.submit('authenticated-token'))
        self.assertTrue(restarted.matches(self.fixture.snapshot))

    def test_expired_pinned_record_cannot_be_reset_by_new_token_between_checks(self):
        self.assertTrue(self.evidence.submit('authenticated-token'))
        self.assertTrue(self.evidence.matches(self.fixture.snapshot))  # First policy check pins ID 6.
        self.now = 110
        self.assertFalse(self.evidence.matches(self.fixture.snapshot))
        self.fixture.claims.update(iat=110, nbf=110, exp=130)
        changed = (self.fixture.jobs[0], {**self.fixture.jobs[1], 'id': 9})
        self.fixture.listing = preflight_evidence.graph_evidence.JobListing(42, 1, 2, changed, True)
        self.assertFalse(self.evidence.submit('authenticated-token'))
        self.assertFalse(self.evidence.matches(self.fixture.snapshot))  # Second policy check must deny.
        record = self.evidence._records[(101, 42, 1)]
        self.assertEqual(record.protected_job_id, 6)
        self.assertEqual(record.expires, 110)

    def test_pinned_expiry_observed_before_match_survives_clock_rollback(self):
        self.assertTrue(self.evidence.submit('authenticated-token'))
        self.assertTrue(self.evidence.matches(self.fixture.snapshot))
        self.now = 110
        self.assertFalse(self.evidence.matches(self.fixture.snapshot))
        self.assertTrue(self.evidence._records[(101, 42, 1)].expired)
        self.now = 100
        self.assertFalse(self.evidence.matches(self.fixture.snapshot))
        self.assertFalse(self.evidence.submit('authenticated-token'))

    def test_pinned_expiry_during_match_refresh_survives_clock_rollback(self):
        self.assertTrue(self.evidence.submit('authenticated-token'))
        self.assertTrue(self.evidence.matches(self.fixture.snapshot))
        original = self.fixture.list_jobs
        def delayed(run_id, attempt):
            self.now = 110
            return original(run_id, attempt)
        self.fixture.list_jobs = delayed
        self.assertFalse(self.evidence.matches(self.fixture.snapshot))
        self.assertTrue(self.evidence._records[(101, 42, 1)].expired)
        self.now = 100
        self.fixture.list_jobs = original
        self.assertFalse(self.evidence.matches(self.fixture.snapshot))
        self.assertFalse(self.evidence.submit('authenticated-token'))

    def test_pinned_expiry_observed_on_submit_survives_clock_rollback(self):
        self.assertTrue(self.evidence.submit('authenticated-token'))
        self.assertTrue(self.evidence.matches(self.fixture.snapshot))
        self.now = 110
        self.assertFalse(self.evidence.submit('authenticated-token'))
        self.assertTrue(self.evidence._records[(101, 42, 1)].expired)
        self.now = 100
        self.assertFalse(self.evidence.submit('authenticated-token'))
        self.assertFalse(self.evidence.matches(self.fixture.snapshot))

    def test_pinned_expiry_during_submit_read_survives_clock_rollback(self):
        self.assertTrue(self.evidence.submit('authenticated-token'))
        self.assertTrue(self.evidence.matches(self.fixture.snapshot))
        original = self.fixture.list_jobs
        def delayed(run_id, attempt):
            self.now = 110
            return original(run_id, attempt)
        self.fixture.list_jobs = delayed
        self.assertFalse(self.evidence.submit('authenticated-token'))
        self.assertTrue(self.evidence._records[(101, 42, 1)].expired)
        self.now = 100
        self.fixture.list_jobs = original
        self.assertFalse(self.evidence.submit('authenticated-token'))
        self.assertFalse(self.evidence.matches(self.fixture.snapshot))

    def test_expired_pinned_entries_consume_bounded_capacity_unpinned_entries_do_not(self):
        self.assertTrue(self.evidence.submit('authenticated-token'))
        self.assertTrue(self.evidence.matches(self.fixture.snapshot))
        self.now = 110
        self.fixture.claims.update(run_id='43', iat=110, nbf=110, exp=130)
        jobs = tuple({**job, 'run_id': 43} for job in self.fixture.jobs)
        self.fixture.listing = preflight_evidence.graph_evidence.JobListing(43, 1, 2, jobs, True)
        self.assertFalse(self.evidence.submit('authenticated-token'))
        self.assertEqual(len(self.evidence._records), 1)
        self.assertEqual(next(iter(self.evidence._records.values())).protected_job_id, 6)

        unpinned = preflight_evidence.PreflightEvidence(self.fixture.cfg, self.fixture.validate,
                                                       lambda: contextlib.nullcontext(self.fixture), clock=lambda: self.now, capacity=1)
        self.now = 100
        self.fixture.claims.update(run_id='42', iat=90, nbf=90, exp=110)
        self.fixture.listing = preflight_evidence.graph_evidence.JobListing(42, 1, 2, self.fixture.jobs, True)
        self.assertTrue(unpinned.submit('authenticated-token'))  # No policy check, so no pin.
        self.now = 110
        self.fixture.claims.update(run_id='43', iat=110, nbf=110, exp=130)
        self.fixture.listing = preflight_evidence.graph_evidence.JobListing(43, 1, 2, jobs, True)
        self.assertTrue(unpinned.submit('authenticated-token'))
        self.assertNotIn((101, 42, 1), unpinned._records)
        self.assertEqual(len(unpinned._records), 1)

    def test_concurrent_first_matches_pin_only_one_protected_job_id(self):
        self.assertTrue(self.evidence.submit('authenticated-token'))
        barrier = threading.Barrier(2)
        lock = threading.Lock()
        next_ids = iter((6, 9))
        def factory():
            with lock:
                protected_id = next(next_ids)
            class Reader:
                def list_jobs(self, run, attempt):
                    barrier.wait(timeout=5)
                    jobs = (self_fixture.jobs[0], {**self_fixture.jobs[1], 'id': protected_id})
                    return preflight_evidence.graph_evidence.JobListing(run, attempt, 2, jobs, True)
            return contextlib.nullcontext(Reader())
        self_fixture = self.fixture
        self.evidence.reader_factory = factory
        results = []
        workers = [threading.Thread(target=lambda: results.append(self.evidence.matches(self.fixture.snapshot)))
                   for _ in range(2)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join(timeout=10)
            self.assertFalse(worker.is_alive())
        self.assertEqual(sorted(results), [False, True])

    def test_expiry_during_job_refresh_denies(self):
        self.assertTrue(self.evidence.submit('authenticated-token'))
        original = self.fixture.list_jobs
        def delayed(run_id, attempt):
            self.now = 110
            return original(run_id, attempt)
        self.fixture.list_jobs = delayed
        self.assertFalse(self.evidence.matches(self.fixture.snapshot))

    def test_capacity_and_resource_limit_are_fail_closed(self):
        self.assertTrue(self.evidence.submit('authenticated-token'))
        self.fixture.claims['run_id'] = '43'
        self.fixture.jobs = tuple({**job, 'run_id': 43} for job in self.fixture.jobs)
        self.fixture.listing = preflight_evidence.graph_evidence.JobListing(43, 1, 2, self.fixture.jobs, True)
        self.assertFalse(self.evidence.submit('authenticated-token'))
        self.assertFalse(self.evidence.matches({**self.fixture.snapshot, 'run_id': 43}))
        for _ in range(8):
            self.assertTrue(self.evidence._inflight.acquire(blocking=False))
        try:
            self.assertFalse(self.evidence.submit('authenticated-token'))
        finally:
            for _ in range(8):
                self.evidence._inflight.release()


class RunnerIntegrationTests(unittest.TestCase):
    def test_reader_configuration_requires_separate_app_installation_and_key(self):
        import host_runner
        import tempfile
        fixture = test_graph_evidence.GraphEvidenceTests()
        fixture.setUp()
        settings = {
            'policy': {'owner': 'acme', 'repo': 'project', 'repository_id': 101,
                       'installation_id': 19, 'default_branch': 'main',
                       'environment_name': 'release', 'environment_id': 23,
                       'opt_in_name': 'REPO_INIT_RELEASE_ENABLED',
                       'rules': [{'workflow_id': 7, 'path': '.github/workflows/release.yml',
                                  'event': 'push', 'operation': 'bootstrap'}]},
            'policy_app_id': 22, 'release_app_id': 23, 'release_installation_id': 20,
            'permissions': {'deployments': 'write', 'actions': 'read',
                            'actions_variables': 'read', 'contents': 'read'},
            'preflight': {**dataclasses.asdict(fixture.cfg), 'reviewed_sha256': list(fixture.cfg.reviewed_sha256),
                          'expected_job_names': list(fixture.cfg.expected_job_names)},
        }
        controls = lambda *_: (lambda *_: True, lambda *_: None, lambda *_: None)
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp).resolve()
            policy_key = temp / 'policy.pem'
            policy_key.write_text('test')
            linked_key = temp / 'linked.pem'
            import os
            os.link(policy_key, linked_key)
            valid = {'app_id': 24, 'installation_id': 21, 'private_key_path': str(temp / 'reader.pem')}
            invalid = (None, {**valid, 'app_id': 22}, {**valid, 'app_id': 23},
                       {**valid, 'installation_id': 19}, {**valid, 'installation_id': 20},
                       {**valid, 'private_key_path': 'relative-key'},
                       {**valid, 'private_key_path': str(policy_key)},
                       {**valid, 'private_key_path': str(linked_key)})
            for reader in invalid:
                with self.subTest(reader=reader):
                    if reader is None:
                        settings['preflight'].pop('reader', None)
                    else:
                        settings['preflight']['reader'] = reader
                    with self.assertRaises(host_runner.app_host.HostError):
                        host_runner.build_host(settings, b'secret', str(policy_key), str(temp / 'db'), controls)

    def test_opt_in_requires_matching_evidence_before_operator_verifier(self):
        import tempfile
        import host_runner
        fixture = test_graph_evidence.GraphEvidenceTests()
        fixture.setUp()
        settings = {
            'policy': {'owner': 'acme', 'repo': 'project', 'repository_id': 101,
                       'installation_id': 19, 'default_branch': 'main',
                       'environment_name': 'release', 'environment_id': 23,
                       'opt_in_name': 'REPO_INIT_RELEASE_ENABLED',
                       'rules': [{'workflow_id': 7, 'path': '.github/workflows/release.yml',
                                  'event': 'push', 'operation': 'bootstrap'}]},
            'policy_app_id': 22, 'release_app_id': 23, 'release_installation_id': 20,
            'permissions': {'deployments': 'write', 'actions': 'read', 'actions_variables': 'read',
                            'contents': 'read'},
            'preflight': {**dataclasses.asdict(fixture.cfg), 'reviewed_sha256': list(fixture.cfg.reviewed_sha256),
                          'expected_job_names': list(fixture.cfg.expected_job_names)},
        }
        calls = []
        def controls(config, evidence):
            def operation(snapshot, github):
                calls.append(snapshot['run_id'])
                return True
            return operation, lambda *_: None, lambda *_: None, lambda *_: None
        with tempfile.TemporaryDirectory() as temp:
            settings['preflight']['reader'] = {
                'app_id': 24, 'installation_id': 21,
                'private_key_path': str(Path(temp).resolve() / 'reader.pem'),
            }
            host_runner.app_host.Store.initialize_fresh_offline(str(Path(temp) / 'db'), operator_attests_new_and_reviewed=True)
            host = host_runner.build_host(settings, b'secret', 'key', str(Path(temp) / 'db'), controls)
            self.assertIsInstance(host, preflight_evidence.PreflightIngress)
            self.assertFalse(host.webhook.operation_verifier(fixture.snapshot, None))
            self.assertEqual(calls, [])
            evidence = host.evidence
            client = SimpleNamespace(token='test-token', opener=object(), revoke_installation_token=mock.Mock())
            with mock.patch.object(host_runner.app_host, 'installation_client', side_effect=AssertionError('policy token forbidden')), \
                    mock.patch.object(host_runner.app_host, 'graph_installation_client', return_value=client) as client_factory, \
                    mock.patch.object(host_runner.graph_github, 'GitHubGraphReader') as graph_reader:
                with evidence.reader_factory():
                    client.revoke_installation_token.assert_not_called()
                self.assertEqual(graph_reader.call_args.kwargs['max_jobs'], 2)
                self.assertEqual(client_factory.call_args.args[1], 24)
                self.assertEqual(client_factory.call_args.kwargs['installation_id'], 21)
                client.revoke_installation_token.assert_called_once_with()
            client.revoke_installation_token.reset_mock()
            with mock.patch.object(host_runner.app_host, 'graph_installation_client', return_value=client), \
                    mock.patch.object(host_runner.graph_github, 'GitHubGraphReader', side_effect=ValueError('invalid reader')):
                with self.assertRaises(ValueError):
                    with evidence.reader_factory():
                        self.fail('reader construction must fail')
                client.revoke_installation_token.assert_called_once_with()
            evidence.validator = fixture.validate
            evidence.clock = lambda: 100
            fixture.listing = preflight_evidence.graph_evidence.JobListing(
                42, 1, 2, fixture.jobs, True)
            fixture.read_workflow = fixture.read
            evidence.reader_factory = lambda: contextlib.nullcontext(fixture)
            self.assertTrue(evidence.submit('authenticated-token'))
            self.assertFalse(host.webhook.operation_verifier({**fixture.snapshot, 'run_id': 43}, None))
            self.assertEqual(calls, [])
            self.assertTrue(host.webhook.operation_verifier(fixture.snapshot, None))
            self.assertEqual(calls, [42])
            settings['permissions']['contents'] = 'write'
            with self.assertRaises(host_runner.app_host.HostError):
                host_runner.build_host(settings, b'secret', 'key', str(Path(temp) / 'db2'), controls)
            settings['permissions']['contents'] = 'read'
            settings['preflight']['reviewed_sha256'] = ['caller-selected']
            with self.assertRaises(host_runner.app_host.HostError):
                host_runner.build_host(settings, b'secret', 'key', str(Path(temp) / 'db3'), controls)
            settings['preflight']['reviewed_sha256'] = list(fixture.cfg.reviewed_sha256)
            settings['preflight']['api_origin'] = 'https://other.invalid'
            with self.assertRaises(host_runner.app_host.HostError):
                host_runner.build_host(settings, b'secret', 'key', str(Path(temp) / 'db-origin'), controls)
            settings['preflight']['api_origin'] = fixture.cfg.api_origin
            for names in (None, [], ['preflight'], ['preflight', 'preflight'], ['preflight', 'release', 'extra']):
                with self.subTest(names=names):
                    if names is None:
                        settings['preflight'].pop('expected_job_names', None)
                    else:
                        settings['preflight']['expected_job_names'] = names
                    with self.assertRaises(host_runner.app_host.HostError):
                        host_runner.build_host(settings, b'secret', 'key', str(Path(temp) / 'db4'), controls)



class WorkflowSelectionTests(unittest.TestCase):
    def setUp(self):
        self.graph = test_graph_evidence.GraphEvidenceTests()
        self.graph.setUp()
        self.workflow_inputs = [
            (7, "release.yml", "push", "bootstrap"),
            (9, "candidate.yml", "workflow_run", "rc_update"),
            (13, "publish.yml", "push", "stable_publish"),
        ]
        self.configs = []
        for workflow_id, name, event, _ in self.workflow_inputs:
            path = f".github/workflows/{name}"
            self.configs.append(dataclasses.replace(
                self.graph.cfg, run_workflow_id=workflow_id, event=event, workflow_path=path,
                workflow_ref=f"acme/project/{path}@refs/heads/main",
            ))

    def test_authenticated_route_and_exact_authoritative_snapshot(self):
        def validate(token, issuer, audience):
            if token == "unsigned":
                raise preflight_evidence.oidc_validator.OIDCDenied("fixture")
            return claims

        entries = [
            preflight_evidence.PreflightEvidence(
                config, validate, lambda: contextlib.nullcontext(self.graph), clock=lambda: 100,
            )
            for config in self.configs
        ]
        router = preflight_evidence.PreflightEvidenceByWorkflow(entries)
        self.graph.read_workflow = lambda path, sha: self.graph.contents
        for index, config in enumerate(self.configs):
            with self.subTest(workflow=config.workflow_path):
                claims = {**self.graph.claims, "workflow_ref": config.workflow_ref, "event_name": config.event}
                self.assertFalse(router.submit("unsigned"))
                self.assertTrue(router.submit("authenticated"))
                snapshot = {**self.graph.snapshot, "workflow_id": config.run_workflow_id,
                            "workflow_path": config.workflow_path, "event": config.event}
                self.assertTrue(router.matches(snapshot))
                for other in self.configs[:index] + self.configs[index + 1:]:
                    self.assertFalse(router.matches({**snapshot, "workflow_id": other.run_workflow_id}))
                    self.assertFalse(router.matches({**snapshot, "workflow_path": other.workflow_path}))
                other_event = "workflow_run" if config.event == "push" else "push"
                self.assertFalse(router.matches({**snapshot, "event": other_event}))
                self.assertFalse(router.matches({**snapshot, "attempt": 2}))
                self.assertFalse(router.matches({**snapshot, "repository_id": 999}))

    def test_host_startup_rejects_ambiguous_or_cross_bound_configuration(self):
        import tempfile
        import host_runner

        def graph_data(config):
            data = dataclasses.asdict(config)
            for name in ("reviewed_sha256", "expected_job_names"):
                data[name] = list(data[name])
            return data

        settings = {
            "policy": {"owner": "acme", "repo": "project", "repository_id": 101,
                       "installation_id": 19, "default_branch": "main", "environment_name": "release",
                       "environment_id": 23, "opt_in_name": "REPO_INIT_RELEASE_ENABLED",
                       "rules": [
                           {"workflow_id": workflow_id, "path": f".github/workflows/{name}",
                            "event": event, "operation": operation}
                           for workflow_id, name, event, operation in self.workflow_inputs
                       ]},
            "policy_app_id": 22, "release_app_id": 23, "release_installation_id": 20,
            "permissions": {"deployments": "write", "actions": "read", "actions_variables": "read",
                            "contents": "read"},
        }
        controls = mock.Mock(return_value=tuple(mock.Mock() for _ in range(4)))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp).resolve()
            database = str(path / "db")
            host_runner.app_host.Store.initialize_fresh_offline(database, operator_attests_new_and_reviewed=True)
            reader = {"app_id": 24, "installation_id": 21, "private_key_path": str(path / "reader.pem")}
            graphs = [graph_data(config) for config in self.configs]
            settings["preflight"] = {"reader": reader, "workflows": graphs}
            host = host_runner.build_host(settings, b"secret", "key", database, controls)
            self.assertIsInstance(host.evidence, preflight_evidence.PreflightEvidenceByWorkflow)
            for config in self.configs:
                candidate = {**self.graph.snapshot, "workflow_id": config.run_workflow_id,
                             "workflow_path": config.workflow_path, "event": config.event}
                self.assertFalse(host.webhook.operation_verifier(candidate, None))

            invalid = [[], [graphs[0], graphs[0]], [{**graphs[1], "event": "push"}],
                       [{**graphs[0], "run_workflow_id": graphs[1]["run_workflow_id"]}],
                       [{**graphs[0], "repository_id": 999}]]
            for workflows in invalid:
                with self.subTest(workflows=workflows), self.assertRaises(host_runner.app_host.HostError):
                    settings["preflight"] = {"reader": reader, "workflows": workflows}
                    host_runner.build_host(settings, b"secret", "key", database, controls)


if __name__ == '__main__':
    unittest.main()
