import contextlib
import dataclasses
import hashlib
import hmac
import importlib.util
import json
from pathlib import Path
import sys
import unittest


PATH = Path(__file__).resolve().parents[1] / "assets/release-protection/policy.py"
SPEC = importlib.util.spec_from_file_location("release_policy", PATH)
policy = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = policy
SPEC.loader.exec_module(policy)


class GitHubFixture:
    def __init__(self):
        self.responses = {
            "/repos/acme/project": {"id": 101, "default_branch": "main"},
            "/repos/acme/project/actions/runs/42": {"id": 42, "head_sha": "a" * 40, "head_branch": "main", "event": "push", "repository": {"id": 101}, "head_repository": {"id": 101}, "status": "waiting", "run_attempt": 3, "workflow_id": 7, "path": ".github/workflows/proposal.yml"},
            "/repos/acme/project/actions/variables/REPO_INIT_RELEASE_ENABLED": {"name": "REPO_INIT_RELEASE_ENABLED", "value": "true"},
            "/repos/acme/project/environments/release": {"id": 23, "name": "release"},
            "/repos/acme/project/actions/runs/42/pending_deployments": [{"environment": {"id": 23, "name": "release"}}],
            "/repos/acme/project/deployments/33": {"id": 33, "environment": "release", "sha": "a" * 40},
            "/repos/acme/project/actions/workflows/7": {"id": 7, "path": ".github/workflows/proposal.yml", "state": "active"},
            "/repos/acme/project/actions/runs/42/attempts/3": {"id": 42, "workflow_id": 7, "run_attempt": 3, "head_sha": "a" * 40, "event": "push"},
        }
        self.posts = []
        self.gets = []

    def get(self, path):
        self.gets.append(path)
        return self.responses[path]

    def post(self, path, data):
        self.posts.append((path, data))


class FakeAdmission:
    def __init__(self, expected):
        self.expected = expected

    def confirm(self, snapshot, github):
        return snapshot == self.expected


class ReleaseProtectionTests(unittest.TestCase):
    def setUp(self):
        self.secret = b"secret-for-test"
        self.config = policy.Config("acme", "project", 101, 19, "main", "release", 23, "REPO_INIT_RELEASE_ENABLED", (
            policy.WorkflowRule(7, ".github/workflows/proposal.yml", "push", "bootstrap"),
            policy.WorkflowRule(8, ".github/workflows/candidate.yml", "workflow_run", "rc_update"),
            policy.WorkflowRule(9, ".github/workflows/stable.yml", "push", "stable_publish"),
        ))
        self.payload = {"action": "requested", "environment": "release", "repository": {"id": 101, "full_name": "acme/project"}, "installation": {"id": 19}, "deployment": {"id": 33}, "sha": "a" * 40, "ref": "refs/heads/main", "event": "push", "deployment_callback_url": "https://api.github.com/repos/acme/project/actions/runs/42/deployment_protection_rule"}
        self.github = GitHubFixture()
        self.seen = []

    def verifier(self, snapshot, github):
        self.seen.append(snapshot)
        return True

    def invoke(self, *, verifier=None, signature=None, secret=None, event="deployment_protection_rule"):
        body = json.dumps(self.payload).encode()
        sig = signature if signature is not None else "sha256=" + hmac.new(self.secret, body, hashlib.sha256).hexdigest()
        return policy.approve(self.config, body, sig, event, self.secret if secret is None else secret,
                              self.github, self.verifier if verifier is None else verifier,
                              lambda key: contextlib.nullcontext(),
                              lambda snapshot, github: contextlib.nullcontext(FakeAdmission(snapshot)))

    def denied(self):
        with self.assertRaises(policy.Denied):
            self.invoke()
        self.assertEqual(self.github.posts, [])

    def test_valid_bootstrap_requires_two_fresh_evidence_checks(self):
        result = self.invoke()
        self.assertEqual(result["operation"], "bootstrap")
        self.assertEqual(result["attempt"], 3)
        self.assertEqual(len(self.seen), 2)
        self.assertEqual(self.github.gets.count("/repos/acme/project/actions/variables/REPO_INIT_RELEASE_ENABLED"), 2)
        self.assertEqual(self.github.posts, [("/repos/acme/project/actions/runs/42/deployment_protection_rule", {"environment_name": "release", "state": "approved"})])

    def test_bad_signature_and_event_rejected_before_api_reads(self):
        with self.assertRaises(policy.Denied):
            self.invoke(signature="sha256=" + "0" * 64)
        with self.assertRaises(policy.Denied):
            self.invoke(event="push")
        with self.assertRaises(policy.Denied):
            self.invoke(signature="sha256=é")
        self.assertFalse(self.github.gets)
        self.assertFalse(self.github.posts)

    def test_bare_webhook_ref_is_retained_for_independent_verification(self):
        self.payload['ref'] = 'main'
        result = self.invoke()
        self.assertEqual(result['ref'], 'refs/heads/main')
        self.assertEqual(result['webhook_ref'], 'main')
        self.assertEqual([snapshot['webhook_ref'] for snapshot in self.seen], ['main', 'main'])

    def test_bare_ref_cannot_approve_without_branch_evidence(self):
        self.payload['ref'] = 'main'
        with self.assertRaises(policy.Denied):
            self.invoke(verifier=lambda snapshot, github: snapshot['webhook_ref'] != 'main')
        self.assertFalse(self.github.posts)

    def test_signed_bare_ref_workflow_dispatch_cannot_reach_callback(self):
        self.payload.update(ref='main', event='workflow_dispatch')
        self.github.responses['/repos/acme/project/actions/runs/42']['event'] = 'workflow_dispatch'
        self.github.responses['/repos/acme/project/actions/runs/42/attempts/3']['event'] = 'workflow_dispatch'
        with self.assertRaisesRegex(policy.Denied, 'Workflow is not authorized'):
            self.invoke()
        self.assertEqual(self.github.posts, [])
        self.assertEqual(self.seen, [])

    def test_wrong_callback_and_webhook_identities_rejected(self):
        for field, value in (("deployment_callback_url", "https://attacker.example/repos/acme/project/actions/runs/42/deployment_protection_rule"), ("ref", "refs/tags/v1"), ("installation", {"id": 20}), ("repository", {"id": 102, "full_name": "acme/project"}), ("deployment", None)):
            with self.subTest(field=field):
                original = self.payload[field]
                self.payload[field] = value
                self.denied()
                self.payload[field] = original

    def test_wrong_workflow_or_untrusted_fork_denied(self):
        run = self.github.responses["/repos/acme/project/actions/runs/42"]
        run["workflow_id"] = 99
        self.denied()
        run["workflow_id"] = 7
        run["head_repository"] = {"id": 102}
        self.denied()

    def test_opt_in_environment_and_attempt_fail_closed(self):
        key = "/repos/acme/project/actions/variables/REPO_INIT_RELEASE_ENABLED"
        self.github.responses[key]["value"] = "false"
        self.denied()
        self.github.responses[key]["value"] = "true"
        pending = "/repos/acme/project/actions/runs/42/pending_deployments"
        self.github.responses[pending] = []
        self.denied()
        self.github.responses[pending] = [{"environment": {"id": 23, "name": "release"}}]
        self.github.responses["/repos/acme/project/actions/runs/42/attempts/3"]["run_attempt"] = 2
        self.denied()

    def test_missing_or_failing_operation_verifier_cannot_approve(self):
        with self.assertRaises(policy.Denied):
            self.invoke(verifier=lambda snapshot, github: False)
        self.assertEqual(self.github.posts, [])
        body = json.dumps(self.payload).encode()
        sig = "sha256=" + hmac.new(self.secret, body, hashlib.sha256).hexdigest()
        with self.assertRaises(policy.Denied):
            policy.approve(self.config, body, sig, "deployment_protection_rule", self.secret, self.github, None, lambda key: contextlib.nullcontext())
        self.assertEqual(self.github.posts, [])

    def test_missing_or_lost_admission_fence_never_approves(self):
        body = json.dumps(self.payload).encode()
        sig = "sha256=" + hmac.new(self.secret, body, hashlib.sha256).hexdigest()
        with self.assertRaises(policy.Denied):
            policy.approve(self.config, body, sig, "deployment_protection_rule", self.secret,
                           self.github, self.verifier, lambda key: contextlib.nullcontext())
        class LostAdmission:
            def __init__(self):
                self.calls = 0
            def confirm(self, snapshot, github):
                self.calls += 1
                return self.calls == 1
        with self.assertRaises(policy.Denied):
            policy.approve(self.config, body, sig, "deployment_protection_rule", self.secret,
                           self.github, self.verifier, lambda key: contextlib.nullcontext(),
                           lambda snapshot, github: contextlib.nullcontext(LostAdmission()))
        self.assertFalse(self.github.posts)

    def test_stale_deployment_replay_is_denied_and_shares_callback_lock(self):
        lock_keys = []
        def lock(key):
            lock_keys.append(key)
            return contextlib.nullcontext()
        def verifier(snapshot, github):
            # Simulate the required independent attempt/deployment binding.
            return snapshot["deployment_id"] == 34 and snapshot["attempt"] == 3
        self.github.responses["/repos/acme/project/deployments/34"] = {"id": 34, "environment": "release", "sha": "a" * 40}
        for deployment_id in (33, 34):
            self.payload["deployment"] = {"id": deployment_id}
            body = json.dumps(self.payload).encode()
            sig = "sha256=" + hmac.new(self.secret, body, hashlib.sha256).hexdigest()
            args = (self.config, body, sig, "deployment_protection_rule", self.secret, self.github,
                    verifier, lock, lambda snapshot, github: contextlib.nullcontext(FakeAdmission(snapshot)))
            if deployment_id == 33:
                with self.assertRaises(policy.Denied):
                    policy.approve(*args)
                self.assertFalse(self.github.posts)
            else:
                policy.approve(*args)
        self.assertEqual(lock_keys, [(101, 42, 23), (101, 42, 23)])
        self.assertEqual(len(self.github.posts), 1)

    def test_operation_must_use_its_approved_event(self):
        self.config = dataclasses.replace(self.config, rules=(
            policy.WorkflowRule(7, ".github/workflows/proposal.yml", "workflow_run", "bootstrap"),
        ))
        self.denied()

    def test_revocation_or_attempt_change_before_callback_fails(self):
        def revoke(snapshot, github):
            github.responses["/repos/acme/project/actions/variables/REPO_INIT_RELEASE_ENABLED"]["value"] = "false"
            return True
        with self.assertRaises(policy.Denied):
            self.invoke(verifier=revoke)
        self.assertEqual(self.github.posts, [])
        self.github.responses["/repos/acme/project/actions/variables/REPO_INIT_RELEASE_ENABLED"]["value"] = "true"
        def rerun(snapshot, github):
            github.responses["/repos/acme/project/actions/runs/42"]["run_attempt"] = 4
            return True
        with self.assertRaises(policy.Denied):
            self.invoke(verifier=rerun)
        self.assertEqual(self.github.posts, [])

    def test_api_failure_fails_closed(self):
        del self.github.responses["/repos/acme/project/actions/workflows/7"]
        self.denied()


if __name__ == "__main__":
    unittest.main()
