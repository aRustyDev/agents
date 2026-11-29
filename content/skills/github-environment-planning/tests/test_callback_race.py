"""Counterexample for treating a host mutex as a GitHub admission fence.

The API model below deliberately models a rerun admitted between the final read
and the callback. It does not assert undocumented GitHub callback internals.
It demonstrates why the callback's run/environment arguments cannot select the
attempt whose evidence the host checked.
"""
import contextlib
import hashlib
import hmac
import json
import unittest

import test_release_protection as fixtures

policy = fixtures.policy


class CallbackRaceTests(unittest.TestCase):
    def test_host_lock_cannot_bind_callback_to_checked_attempt(self):
        case = fixtures.ReleaseProtectionTests()
        case.setUp()
        fixture = fixtures.GitHubFixture()
        checked_attempt = 3
        admitted_attempts = []
        lock_keys = []

        def lock(key):
            lock_keys.append(key)
            return contextlib.nullcontext()

        class UnsafeHostOnlyFence:
            def confirm(self, snapshot, github):
                # This confirms a local lease. It cannot constrain GitHub.
                return snapshot["attempt"] == checked_attempt

        def callback(path, body):
            # Adversarial interleaving: a GitHub-side rerun starts after the
            # last snapshot and before GitHub handles the callback. The API
            # request has no attempt/deployment selector or conditional token.
            fixture.responses["/repos/acme/project/actions/runs/42"]["run_attempt"] = 4
            admitted_attempts.append(fixture.responses["/repos/acme/project/actions/runs/42"]["run_attempt"])
            fixture.posts.append((path, body))

        fixture.post = callback
        body = json.dumps(case.payload).encode()
        signature = "sha256=" + hmac.new(case.secret, body, hashlib.sha256).hexdigest()
        result = policy.approve(
            case.config, body, signature, "deployment_protection_rule", case.secret,
            fixture, lambda snapshot, github: True, lock,
            lambda snapshot, github: contextlib.nullcontext(UnsafeHostOnlyFence()),
        )
        self.assertEqual(result["attempt"], checked_attempt)
        self.assertEqual(lock_keys, [(101, 42, 23)])
        self.assertEqual(admitted_attempts, [4])
        self.assertEqual(fixture.posts[0][1], {"environment_name": "release", "state": "approved"})
        self.assertNotIn("attempt", fixture.posts[0][1])
        self.assertNotIn("deployment_id", fixture.posts[0][1])

    def test_missing_independent_fence_fails_closed(self):
        case = fixtures.ReleaseProtectionTests()
        case.setUp()
        body = json.dumps(case.payload).encode()
        signature = "sha256=" + hmac.new(case.secret, body, hashlib.sha256).hexdigest()
        with self.assertRaises(policy.Denied):
            policy.approve(
                case.config, body, signature, "deployment_protection_rule", case.secret,
                case.github, lambda snapshot, github: True, lambda key: contextlib.nullcontext(),
            )
        self.assertEqual(case.github.posts, [])


if __name__ == "__main__":
    unittest.main()
