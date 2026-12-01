"""Read-only environment discovery is not deployment authorization."""
import importlib.util
import io
import json
from pathlib import Path
import unittest
from unittest import mock
from urllib import error

ASSETS = Path(__file__).resolve().parents[1] / "assets" / "dry-run"
SCRIPT = ASSETS / ".github" / "scripts" / "repo-init-dry-run.py"
SPEC = importlib.util.spec_from_file_location("dry_run", SCRIPT)
reader = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(reader)


class DryRunTests(unittest.TestCase):
    def setUp(self):
        self.env = {"GITHUB_REPOSITORY": "owner/project", "GITHUB_REPOSITORY_ID": "17", "GH_TOKEN": "fake-token"}
        self.requests = []
        self.environment = {"id": 161088068, "name": "stage",
                            "url": "https://api.github.com/repos/owner/project/environments/stage",
                            "protection_rules": [{"type": "required_reviewers"}],
                            "deployment_branch_policy": {"protected_branches": True, "custom_branch_policies": False}}

    def get(self, path, token):
        self.requests.append((path, token))
        if path == "/repos/owner/project":
            return {"id": 17, "full_name": "owner/project"}
        return self.environment

    def test_present_and_ambiguous_404_are_only_inventory(self):
        self.assertEqual(reader.discover("stage", self.env, self.get), "present")
        self.assertEqual([path for path, _ in self.requests], ["/repos/owner/project", "/repos/owner/project/environments/stage"])
        self.environment = None
        self.assertEqual(reader.discover("stage", self.env, self.get), "absent or inaccessible")

    def test_bad_repository_or_environment_response_fails_closed(self):
        with self.assertRaises(reader.Unavailable):
            reader.discover("stage", self.env, lambda *_: {"id": 18, "full_name": "owner/project"})
        self.environment = {"name": "prod"}
        with self.assertRaises(reader.Unavailable):
            reader.discover("stage", self.env, self.get)
        with self.assertRaises(reader.Unavailable):
            reader.discover("../stage", self.env, self.get)

    def test_get_only_uses_expected_host_and_does_not_follow_redirects(self):
        class Response(io.BytesIO):
            status = 200
        opener = mock.Mock()
        opener.open.return_value = Response(json.dumps({"name": "stage"}).encode())
        with mock.patch.object(reader.request, "build_opener", return_value=opener):
            self.assertEqual(reader.get_json("/repos/owner/project/environments/stage", "token"), {"name": "stage"})
        sent = opener.open.call_args.args[0]
        self.assertEqual(sent.get_method(), "GET")
        self.assertEqual(sent.full_url, "https://api.github.com/repos/owner/project/environments/stage")
        with self.assertRaises(reader.Unavailable):
            reader.NoRedirect().redirect_request(None, None, 302, "", {}, "https://other.invalid")

    def test_404_is_ambiguous_and_other_errors_do_not_leak(self):
        opener = mock.Mock()
        with mock.patch.object(reader.request, "build_opener", return_value=opener):
            opener.open.side_effect = error.HTTPError("https://api.github.com", 404, "not found", {}, None)
            self.assertIsNone(reader.get_json("/repos/owner/project/environments/stage", "token"))
            opener.open.side_effect = error.HTTPError("https://api.github.com", 403, "secret", {}, None)
            with self.assertRaises(reader.Unavailable) as caught:
                reader.get_json("/repos/owner/project/environments/stage", "token")
            self.assertNotIn("secret", str(caught.exception))

    def test_workflow_is_manual_read_only_and_does_not_enter_environment(self):
        workflow = (ASSETS / ".github" / "workflows" / "repo-init-deployment-dry-run.yml").read_text()
        self.assertIn("workflow_dispatch:", workflow)
        self.assertIn("actions: read", workflow)
        self.assertNotIn("    environment:", workflow)
        self.assertNotIn("id-token: write", workflow)
        self.assertNotIn("secrets.", workflow)
        self.assertNotIn("gh api", workflow)


if __name__ == "__main__":
    unittest.main()
