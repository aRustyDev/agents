import importlib.util
from pathlib import Path
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'assets/release-protection/operations.py'
spec = importlib.util.spec_from_file_location('operations', SCRIPT)
module = importlib.util.module_from_spec(spec)
import sys
sys.modules[spec.name] = module
spec.loader.exec_module(module)


class Evidence:
    def __init__(self):
        self.allowed = True
        self.observed = {'run_id': 20, 'attempt': 2, 'pr_number': 5, 'head_sha': 'b' * 40}
        self.release = {'pr_number': 5, 'final_head': 'b' * 40, 'squash_sha': 'c' * 40,
                        'assets_digest': 'sha256:' + 'd' * 64,
                        'candidate_stage': {'kind': 'candidate', 'source_sha': 'b' * 40,
                                            'result': 'success', 'run_id': 30, 'run_attempt': 1,
                                            'job_id': 301, 'workflow_id': 8},
                        'squash_stage': {'kind': 'squash', 'source_sha': 'c' * 40,
                                         'result': 'success', 'run_id': 31, 'run_attempt': 1,
                                         'job_id': 311, 'workflow_id': 8,
                                         'assets_digest': 'sha256:' + 'd' * 64}}

    def verify_protections(self, *args): return self.allowed
    def verify_source_ref(self, *args): return self.allowed
    def verify_release_app(self, *args): return self.allowed
    def verify_bootstrap(self, *args): return self.allowed
    def verify_issuance(self, *args): return self.allowed
    def resolve_observer(self, *args): return self.observed
    def resolve_stable(self, *args): return self.release
    def verify_merge(self, *args): return self.allowed
    def verify_stage_receipt(self, *args): return self.allowed
    def verify_publication(self, *args): return self.allowed


class GitHub:
    def __init__(self):
        self.pr = {'number': 5, 'state': 'open', 'user': {'id': 9},
                   'base': {'ref': 'main', 'repo': {'id': 1}},
                   'head': {'ref': 'release', 'sha': 'b' * 40, 'repo': {'id': 1}},
                   'merged': False, 'merge_commit_sha': None}
        self.observer = {'id': 20, 'run_attempt': 2, 'workflow_id': 7, 'status': 'completed',
                         'conclusion': 'success', 'repository': {'id': 1}, 'head_repository': {'id': 1},
                         'event': 'pull_request', 'path': '.github/workflows/observer.yml@main',
                         'pull_requests': [{'number': 5, 'head': {'sha': 'b' * 40}}]}
        self.runs = {20: self.observer, 30: self.stage(30), 31: self.stage(31)}
        self.verified = True
        self.comparison = 'ahead'

    @staticmethod
    def stage(number):
        return {'id': number, 'run_attempt': 1, 'workflow_id': 8, 'status': 'completed',
                'conclusion': 'success', 'repository': {'id': 1},
                'head_repository': {'id': 1}, 'head_branch': 'main'}

    def get(self, path):
        if '/branches/' in path:
            return {'commit': {'sha': 'f' * 40}}
        if '/compare/' in path:
            return {'status': self.comparison}
        if '/actions/runs/' in path:
            number = int(path.split('/actions/runs/')[1].split('/')[0])
            return self.runs[number]
        if '/pulls/' in path:
            return self.pr
        if '/commits/' in path:
            return {'sha': path.rsplit('/', 1)[-1], 'commit': {'verification': {'verified': self.verified}}}
        raise KeyError(path)


class OperationTests(unittest.TestCase):
    def setUp(self):
        config = module.OperationConfig('org', 'repo', 1, 'main', 9, 10, 11, 'release',
                                        7, '.github/workflows/observer.yml', 8)
        self.evidence = Evidence()
        self.api = GitHub()
        self.verifier = module.OperationVerifier(config, self.evidence)
        self.snapshot = {'repository_id': 1, 'installation_id': 12, 'sha': 'a' * 40, 'ref': 'refs/heads/main',
                         'webhook_ref': 'refs/heads/main',
                         'operation': 'bootstrap', 'event': 'push'}

    def test_bootstrap_requires_verified_owner_and_protected_ancestry(self):
        self.assertTrue(self.verifier(self.snapshot, self.api))
        self.evidence.allowed = False
        self.assertFalse(self.verifier(self.snapshot, self.api))
        self.evidence.allowed = True
        self.api.comparison = 'diverged'
        self.assertFalse(self.verifier(self.snapshot, self.api))

    def rc(self):
        self.snapshot.update(operation='rc_update', event='workflow_run')

    def test_rc_rejects_stale_head_and_wrong_origin(self):
        self.rc()
        self.assertTrue(self.verifier(self.snapshot, self.api))
        self.api.pr['head']['sha'] = 'e' * 40
        self.assertFalse(self.verifier(self.snapshot, self.api))
        self.api.pr['head']['sha'] = 'b' * 40
        self.api.pr['head']['repo']['id'] = 2
        self.assertFalse(self.verifier(self.snapshot, self.api))

    def test_rc_rejects_replayed_or_unassociated_observer_attempt(self):
        self.rc()
        self.api.observer['run_attempt'] = 1
        self.assertFalse(self.verifier(self.snapshot, self.api))
        self.api.observer['run_attempt'] = 2
        self.api.observer['pull_requests'] = []
        self.assertFalse(self.verifier(self.snapshot, self.api))

    def test_rc_requires_app_signed_issuance_not_verified_signature_alone(self):
        self.rc()
        self.evidence.verify_issuance = lambda *args: False
        self.assertFalse(self.verifier(self.snapshot, self.api))
        self.evidence.verify_issuance = lambda *args: True
        self.api.verified = False
        self.assertFalse(self.verifier(self.snapshot, self.api))

    def stable(self):
        self.snapshot.update(operation='stable_publish', event='push')
        self.api.pr.update(state='closed', merged=True, merge_commit_sha='c' * 40)

    def test_stable_requires_both_stage_attempts_and_asset_identity(self):
        self.stable()
        self.assertTrue(self.verifier(self.snapshot, self.api))
        self.api.runs[31]['conclusion'] = 'failure'
        self.assertFalse(self.verifier(self.snapshot, self.api))
        self.api.runs[31]['conclusion'] = 'success'
        self.evidence.release['squash_stage']['assets_digest'] = 'sha256:' + 'e' * 64
        self.assertFalse(self.verifier(self.snapshot, self.api))

    def test_stable_rejects_wrong_squash_and_unqualified_receipt(self):
        self.stable()
        self.api.pr['merge_commit_sha'] = 'e' * 40
        self.assertFalse(self.verifier(self.snapshot, self.api))
        self.api.pr['merge_commit_sha'] = 'c' * 40
        self.evidence.verify_stage_receipt = lambda *args: False
        self.assertFalse(self.verifier(self.snapshot, self.api))

    def test_stage_run_must_use_same_repo_and_default_branch(self):
        self.stable()
        self.api.runs[31]['head_repository']['id'] = 2
        self.assertFalse(self.verifier(self.snapshot, self.api))
        self.api.runs[31]['head_repository']['id'] = 1
        self.api.runs[31]['head_branch'] = 'feature'
        self.assertFalse(self.verifier(self.snapshot, self.api))

    def test_missing_evidence_and_wrong_ref_fail_closed(self):
        self.verifier.evidence = None
        self.assertFalse(self.verifier(self.snapshot, self.api))
        self.verifier.evidence = self.evidence
        self.snapshot['ref'] = 'refs/tags/v1.0.0'
        self.assertFalse(self.verifier(self.snapshot, self.api))

    def test_bare_ref_requires_independent_exact_historical_branch_evidence(self):
        self.snapshot['webhook_ref'] = 'main'
        seen = []
        self.evidence.verify_source_ref = lambda snapshot, github: seen.append(snapshot.copy()) or True
        self.assertTrue(self.verifier(self.snapshot, self.api))
        self.assertEqual(seen, [self.snapshot])
        self.evidence.verify_source_ref = lambda *args: False
        self.assertFalse(self.verifier(self.snapshot, self.api))
        self.evidence.verify_source_ref = None
        self.assertFalse(self.verifier(self.snapshot, self.api))
        self.snapshot['webhook_ref'] = 'refs/tags/main'
        self.assertFalse(self.verifier(self.snapshot, self.api))
        self.snapshot.pop('webhook_ref')
        self.assertFalse(self.verifier(self.snapshot, self.api))

    def test_policy_and_release_installations_must_be_independent(self):
        self.snapshot['installation_id'] = 11
        self.assertFalse(self.verifier(self.snapshot, self.api))


if __name__ == '__main__':
    unittest.main()
