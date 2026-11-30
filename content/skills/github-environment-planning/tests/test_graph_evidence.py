import dataclasses
import hashlib
import importlib.util
from pathlib import Path
import sys
import unittest

path = Path(__file__).parents[1] / 'assets/release-protection/graph_evidence.py'
spec = importlib.util.spec_from_file_location('graph_evidence', path)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)


class GraphEvidenceTests(unittest.TestCase):
    def setUp(self):
        # This is a test fixture, not a reviewed production workflow.
        self.contents = b'reviewed test-only workflow bytes'
        self.cfg = module.GraphConfig(101, 7, 'acme/project/.github/workflows/release.yml@refs/heads/main',
                                      '.github/workflows/release.yml', 'refs/heads/main', 'push',
                                      'https://example.invalid/preflight', 'preflight',
                                      (hashlib.sha256(self.contents).hexdigest(),), ('preflight', 'release'))
        self.snapshot = {'repository_id': 101, 'workflow_id': 7, 'workflow_path': self.cfg.workflow_path,
                         'run_id': 42, 'attempt': 1, 'sha': 'a' * 40,
                         'event': 'push', 'ref': 'refs/heads/main'}
        self.claims = {'iss': 'https://token.actions.githubusercontent.com', 'aud': self.cfg.audience,
                       'repository_id': '101', 'run_id': '42', 'run_attempt': '1',
                       'workflow_ref': self.cfg.workflow_ref, 'ref': self.cfg.default_ref, 'ref_type': 'branch',
                       'event_name': 'push', 'sha': 'a' * 40, 'workflow_sha': 'b' * 40,
                       'check_run_id': '5', 'iat': 90, 'nbf': 90, 'exp': 110}
        self.jobs = ({'id': 5, 'run_id': 42, 'run_attempt': 1, 'name': 'preflight',
                      'status': 'completed', 'conclusion': 'success', 'head_sha': 'a' * 40,
                      'check_run_url': 'https://api.github.com/repos/acme/project/check-runs/5'},
                     {'id': 6, 'run_id': 42, 'run_attempt': 1, 'name': 'release',
                      'status': 'waiting', 'conclusion': None, 'head_sha': 'a' * 40,
                      'check_run_url': 'https://api.github.com/repos/acme/project/check-runs/6'})
        self.listing = module.JobListing(42, 1, 2, self.jobs, True)
        self.validated = []
        self.reads = []
        self.evidence = module.GraphEvidence(self.cfg, self.validate, self.list_jobs, self.read, lambda: 100)

    def validate(self, token, issuer, audience):
        self.validated.append((token, issuer, audience))
        if token != 'authenticated-token':
            raise ValueError('Signature invalid')
        return dict(self.claims)

    def list_jobs(self, run_id, attempt):
        return self.listing

    def read(self, path, sha):
        self.reads.append((path, sha))
        return self.contents

    def verify(self):
        return self.evidence.verify('authenticated-token', self.snapshot)

    def test_verified_evidence_uses_signed_workflow_commit_not_head(self):
        self.assertTrue(self.verify())
        self.assertEqual(self.reads, [(self.cfg.workflow_path, 'b' * 40)])
        self.assertEqual(self.validated[0][1:], ('https://token.actions.githubusercontent.com', self.cfg.audience))

    def test_signed_check_run_url_is_distinct_from_api_job_id(self):
        preflight = {**self.jobs[0], 'id': 42_001}
        self.listing = dataclasses.replace(self.listing, jobs=(preflight, self.jobs[1]))
        self.assertTrue(self.verify())
        for bad_url in ('https://evil.invalid/repos/acme/project/check-runs/5',
                        'https://api.github.com/repos/acme/other/check-runs/5',
                        'https://api.github.com/repos/acme/project/check-runs/500',
                        'https://api.github.com/repos/acme/project/check-runs/5?extra=1',
                        self.jobs[1]['check_run_url'], None):
            with self.subTest(check_run_url=bad_url):
                changed = {**preflight, 'check_run_url': bad_url}
                self.listing = dataclasses.replace(self.listing, jobs=(changed, self.jobs[1]))
                self.assertFalse(self.verify())

    def test_api_origin_is_reviewed_and_exact(self):
        for origin in ('http://api.github.com', 'https://user@api.github.com',
                       'https://api.github.com?query=1', 'https://api.github.com/other'):
            with self.subTest(origin=origin):
                self.evidence.config = dataclasses.replace(self.cfg, api_origin=origin)
                self.assertFalse(self.verify())
        self.evidence.config = dataclasses.replace(self.cfg, api_origin='https://ghe.invalid/api/v3')
        jobs = tuple({**job, 'check_run_url': job['check_run_url'].replace(
            'https://api.github.com', 'https://ghe.invalid/api/v3')} for job in self.jobs)
        self.listing = dataclasses.replace(self.listing, jobs=jobs)
        self.assertTrue(self.verify())

    def test_plain_claims_and_failed_signature_are_rejected(self):
        self.assertFalse(self.evidence.verify(self.claims, self.snapshot))
        self.assertEqual(self.validated, [])
        self.assertFalse(self.evidence.verify('forged-token', self.snapshot))
        self.assertEqual(self.reads, [])
        self.evidence.validate_token = None
        self.assertFalse(self.verify())

    def test_identity_and_time_mismatch_are_rejected(self):
        mutations = {'iss': 'https://evil.invalid', 'aud': 'wrong', 'repository_id': '102', 'run_id': '43',
                     'run_attempt': '2', 'workflow_ref': 'other', 'ref': 'refs/tags/main', 'ref_type': 'tag', 'event_name': 'workflow_run',
                     'sha': 'c' * 40, 'workflow_sha': 'invalid', 'check_run_id': '6', 'iat': 101, 'nbf': 101,
                     'exp': 100, 'job_workflow_ref': 'external', 'job_workflow_sha': 'c' * 40}
        for key, value in mutations.items():
            with self.subTest(key=key):
                old = dict(self.claims)
                self.claims[key] = value
                self.assertFalse(self.verify())
                self.claims = old
        for key in ('iss', 'aud', 'run_id', 'run_attempt', 'ref_type', 'workflow_sha', 'check_run_id', 'exp', 'iat'):
            with self.subTest(missing=key):
                old = dict(self.claims)
                del self.claims[key]
                self.assertFalse(self.verify())
                self.claims = old

    def test_job_workflow_claims_must_both_match_the_caller(self):
        self.claims['job_workflow_ref'] = self.cfg.workflow_ref
        self.assertFalse(self.verify())
        self.claims['job_workflow_sha'] = 'b' * 40
        self.assertTrue(self.verify())
        self.claims['job_workflow_ref'] = 'acme/other/.github/workflows/release.yml@refs/heads/main'
        self.assertFalse(self.verify())
        self.claims['job_workflow_ref'] = self.cfg.workflow_ref
        self.claims['job_workflow_sha'] = 'c' * 40
        self.assertFalse(self.verify())
        del self.claims['job_workflow_ref']
        self.assertFalse(self.verify())

    def test_snapshot_mismatch_and_later_attempt_are_rejected(self):
        for key, value in [('repository_id', 102), ('workflow_id', 8), ('workflow_path', 'other'),
                           ('attempt', 2), ('run_id', 43), ('ref', 'refs/tags/main'),
                           ('sha', 'c' * 40), ('sha', 'A' * 40), ('sha', 'short'), ('event', 'workflow_run')]:
            with self.subTest(key=key):
                original = self.snapshot[key]
                self.snapshot[key] = value
                self.assertFalse(self.verify())
                self.snapshot[key] = original

    def test_incomplete_duplicate_and_wrong_attempt_jobs_rejected(self):
        bad = [dataclasses.replace(self.listing, complete=False),
               dataclasses.replace(self.listing, total_count=3),
               dataclasses.replace(self.listing, attempt=2),
               dataclasses.replace(self.listing, jobs=(self.jobs[0], self.jobs[0])),
               dataclasses.replace(self.listing, jobs=(self.jobs[0], {**self.jobs[1], 'name': 'preflight'})),
               dataclasses.replace(self.listing, jobs=(self.jobs[0], {**self.jobs[1], 'run_attempt': 2})),
               dataclasses.replace(self.listing, jobs=(self.jobs[0], {**self.jobs[1], 'run_id': 43}))]
        for listing in bad:
            with self.subTest(listing=listing):
                self.listing = listing
                self.assertFalse(self.verify())
        self.evidence.list_jobs = None
        self.assertFalse(self.verify())

    def test_workflow_bytes_and_trust_anchor_are_required(self):
        self.contents += b'\n'
        self.assertFalse(self.verify())
        self.contents = b'reviewed test-only workflow bytes'
        self.evidence.read_workflow = None
        self.assertFalse(self.verify())
        self.evidence.read_workflow = self.read
        self.evidence.config = dataclasses.replace(self.cfg, reviewed_sha256=())
        self.assertFalse(self.verify())
        self.evidence.config = dataclasses.replace(self.cfg, reviewed_sha256=('wrong',))
        self.assertFalse(self.verify())

    def test_reviewed_two_job_shape_rejects_extra_or_invalid_configuration(self):
        extra = {'id': 7, 'run_id': 42, 'run_attempt': 1, 'name': 'release (matrix)'}
        self.listing = module.JobListing(42, 1, 3, self.jobs + (extra,), True)
        self.assertFalse(self.verify())
        self.listing = module.JobListing(42, 1, 1, (self.jobs[0],), True)
        self.assertTrue(self.verify())  # Dependent job may not be scheduled yet.
        for names in ((), ('preflight',), ('preflight', 'preflight'), ('other', 'release'),
                      ('preflight', 'release', 'extra')):
            with self.subTest(names=names):
                self.evidence.config = dataclasses.replace(self.cfg, expected_job_names=names)
                self.assertFalse(self.verify())

    def test_adapter_exception_fails_closed(self):
        def fail(*args):
            raise RuntimeError('unavailable')
        for attribute in ('validate_token', 'list_jobs', 'read_workflow'):
            with self.subTest(adapter=attribute):
                original = getattr(self.evidence, attribute)
                setattr(self.evidence, attribute, fail)
                self.assertFalse(self.verify())
                setattr(self.evidence, attribute, original)


if __name__ == '__main__':
    unittest.main()
