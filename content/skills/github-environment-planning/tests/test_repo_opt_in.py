"""Regression tests for the repository-level deployment opt-in reader."""
import importlib.util
from pathlib import Path
import unittest
from unittest import mock
from urllib import error


SCRIPT = Path(__file__).resolve().parents[1] / "assets/scripts/repo-opt-in.py"
SPEC = importlib.util.spec_from_file_location("repo_opt_in", SCRIPT)
reader = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(reader)


class RepoOptInTests(unittest.TestCase):
    def setUp(self):
        self.environment = {
            "GITHUB_REPOSITORY": "owner/project",
            "GITHUB_REPOSITORY_ID": "17",
            "GH_TOKEN": "fake-repository-token",
        }
        self.repo = {"id": 17, "full_name": "owner/project"}
        self.variable = {"name": "REPO_INIT_STAGE_ENABLED", "value": "true"}
        self.calls = []

    def get(self, path, token):
        self.calls.append((path, token))
        return self.repo if path == "/repos/owner/project" else self.variable

    def test_queries_named_repository_and_exact_repository_variable(self):
        self.assertEqual(reader.check_opt_in("stage", self.environment, self.get), "REPO_INIT_STAGE_ENABLED")
        self.assertEqual([path for path, _ in self.calls], [
            "/repos/owner/project", "/repos/owner/project/actions/variables/REPO_INIT_STAGE_ENABLED"
        ])
        self.assertTrue(all(token == self.environment["GH_TOKEN"] for _, token in self.calls))

    def test_fresh_check_observes_revocation(self):
        reader.check_opt_in("stage", self.environment, self.get)
        self.variable["value"] = "false"
        with self.assertRaises(reader.Blocked):
            reader.check_opt_in("stage", self.environment, self.get)
        self.assertEqual(len(self.calls), 4)

    def test_non_exact_or_non_repository_opt_in_does_not_enable(self):
        for value in ("TRUE", " true", "true\n", "false", True, None):
            with self.subTest(value=value):
                self.variable["value"] = value
                with self.assertRaises(reader.Blocked):
                    reader.check_opt_in("stage", self.environment, self.get)
        self.variable = {"name": "REPO_INIT_PROD_ENABLED", "value": "true"}
        with self.assertRaises(reader.Blocked):
            reader.check_opt_in("stage", self.environment, self.get)

    def test_wrong_repository_and_missing_identity_or_token_fail_closed(self):
        for wrong in ({"id": 18, "full_name": "owner/project"}, {"id": 17, "full_name": "other/project"}):
            self.repo = wrong
            with self.subTest(wrong=wrong), self.assertRaises(reader.Blocked):
                reader.check_opt_in("stage", self.environment, self.get)
        for key, value in (("GITHUB_REPOSITORY", "owner/../secret"), ("GITHUB_REPOSITORY", "owner/.."), ("GITHUB_REPOSITORY_ID", ""), ("GH_TOKEN", ""), ("GITHUB_API_URL", "https://example.org/api/v3")):
            env = {**self.environment, key: value}
            with self.subTest(key=key), self.assertRaises(reader.Blocked):
                reader.check_opt_in("stage", env, self.get)

    def test_missing_or_denied_repository_variable_fails_closed(self):
        def unavailable(path, token):
            if path.endswith("ENABLED"):
                raise reader.Blocked("GitHub API request was unavailable or invalid")
            return self.repo
        with self.assertRaises(reader.Blocked):
            reader.check_opt_in("stage", self.environment, unavailable)

    def test_reader_does_not_follow_redirect_or_expose_token(self):
        handler = reader.NoRedirect()
        with self.assertRaises(reader.Blocked):
            handler.redirect_request(None, None, 302, "", {}, "https://evil.invalid")
        opener = mock.Mock()
        opener.open.side_effect = error.URLError("secret text should never appear")
        with mock.patch.object(reader.request, "build_opener", return_value=opener):
            with self.assertRaises(reader.Blocked) as result:
                reader.github_json("/repos/owner/project", "secret-token")
        self.assertNotIn("secret", str(result.exception))

    def test_unexpected_json_and_oversize_response_fail(self):
        class Response:
            status = 200
            def __init__(self, data):
                self.data = data
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self, length):
                return self.data[:length]
        opener = mock.Mock()
        with mock.patch.object(reader.request, "build_opener", return_value=opener):
            for data in (b"[1, 2]", b"{invalid", b"x" * (reader.MAX_RESPONSE_BYTES + 1)):
                opener.open.return_value = Response(data)
                with self.subTest(size=len(data)), self.assertRaises(reader.Blocked):
                    reader.github_json("/repos/owner/project", "token")


if __name__ == "__main__":
    unittest.main()
