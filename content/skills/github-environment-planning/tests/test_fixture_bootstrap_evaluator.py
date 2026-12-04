import contextlib
from dataclasses import replace
import hashlib
import hmac
import io
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).parents[1] / "assets/release-protection"))
import app_host
import fixture_bootstrap_evaluator as fixture
import graph_evidence
import preflight_evidence


class FixtureBootstrapTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store = app_host.Store.initialize_fresh_offline(
            str(Path(directory.name) / "queue.sqlite"), operator_attests_new_and_reviewed=True)
        self.secret = b"test-webhook-key"
        self.workflow = b"reviewed fixture workflow"
        self.sha = "a" * 40
        self.settings = fixture.Settings(
            1, 2, 3, 4, 5, self.sha, hashlib.sha256(self.workflow).hexdigest(),
            fixture.Reader(6, 7, "/test/graph.key"), fixture.Reader(8, 9, "/test/snapshot.key"),
        )
        repository = {"id": fixture.REPOSITORY_ID, "default_branch": "main"}
        run = {"id": 10, "workflow_id": 5, "head_sha": self.sha, "event": "push", "head_branch": "main",
               "repository": repository, "head_repository": repository, "status": "waiting",
               "run_attempt": 1, "path": fixture.WORKFLOW_PATH}
        environment = {"id": 4, "name": "release"}
        self.push = {
            "action": "requested", "environment": "release", "sha": self.sha, "ref": "main", "event": "push",
            "repository": {**repository, "full_name": f"{fixture.OWNER}/{fixture.REPO}"},
            "installation": {"id": 2}, "deployment": {"id": 11},
            "deployment_callback_url": fixture.API_ORIGIN + fixture.PREFIX
            + "/actions/runs/10/deployment_protection_rule",
        }
        self.variable_key = f"/actions/variables/{fixture.OPT_IN}"
        self.responses = {
            "": repository, "/actions/runs/10": run, "/actions/runs/10/attempts/1": run,
            self.variable_key: {"name": fixture.OPT_IN, "value": "true"},
            "/environments/release": environment,
            "/environments/release/deployment_protection_rules/3": {"id": 3, "enabled": True, "app": {"id": 1}},
            "/actions/runs/10/pending_deployments": [{"environment": environment}],
            "/deployments/11": {"id": 11, "environment": "release", "sha": self.sha},
            "/actions/workflows/5": {"id": 5, "path": fixture.WORKFLOW_PATH, "state": "active"},
        }
        self.jobs = graph_evidence.JobListing(10, 1, 2, (
            self.job(20, fixture.JOB_NAMES[0], 100, "completed", "success"),
            self.job(21, fixture.JOB_NAMES[1], 101, "waiting", None),
        ), True)
        self.now = int(time.time())
        self.reads = []
        self.graph = preflight_evidence.PreflightEvidence(
            self.settings.graph_config(), self.validate, lambda: contextlib.nullcontext(self),
            clock=lambda: self.now,
        )
        self.evaluator = fixture.Evaluator(
            self.settings, self.secret, self.store, self.graph, lambda: contextlib.nullcontext(self),
        )
        self.ingress = preflight_evidence.PreflightIngress(self.evaluator, self.graph)
        self.delivery = "4daabf78-f4b1-4dab-bd3f-693330725b13"

    def validate(self, token, issuer, audience):
        self.assertEqual(token, "synthetic-authenticated-token")
        return {
            "iss": issuer, "aud": audience, "repository_id": str(fixture.REPOSITORY_ID),
            "run_id": "10", "run_attempt": "1", "workflow_ref": self.settings.graph_config().workflow_ref,
            "event_name": "push", "ref": "refs/heads/main", "ref_type": "branch", "sha": self.sha,
            "workflow_sha": self.sha, "check_run_id": "100", "iat": self.now - 1, "exp": self.now + 100,
        }

    def job(self, job_id, name, check_id, status, conclusion):
        return {
            "id": job_id, "name": name, "run_id": 10, "run_attempt": 1, "head_sha": self.sha,
            "check_run_url": f"{fixture.API_ORIGIN}{fixture.PREFIX}/check-runs/{check_id}",
            "status": status, "conclusion": conclusion,
        }

    def list_jobs(self, run_id, attempt):
        self.assertEqual((run_id, attempt), (10, 1))
        return self.jobs

    def read_workflow(self, path, sha):
        self.assertEqual((path, sha), (fixture.WORKFLOW_PATH, self.sha))
        return self.workflow

    def get(self, path):
        path = path.removeprefix(fixture.PREFIX)
        self.reads.append(path)
        if path == self.variable_key and self.reads.count(path) == 2 and getattr(self, "revoke_opt_in", False):
            return {"name": fixture.OPT_IN, "value": "false"}
        return self.responses[path]

    def send(self, route, body, **headers):
        env = {"PATH_INFO": route, "REQUEST_METHOD": "POST", "wsgi.url_scheme": "https",
               "CONTENT_LENGTH": str(len(body)), "CONTENT_TYPE": "text/plain",
               "wsgi.input": io.BytesIO(body), **headers}
        statuses = []
        self.ingress(env, lambda status, _headers: statuses.append(status))
        return statuses[0]

    def submit(self):
        return self.send("/preflight", b"synthetic-authenticated-token")

    def webhook(self, signed=True):
        body = json.dumps(self.push).encode()
        signature = hmac.new(self.secret, body, hashlib.sha256).hexdigest() if signed else "a" * 64
        return self.send("/webhook", body, HTTP_X_HUB_SIGNATURE_256=f"sha256={signature}",
                         HTTP_X_GITHUB_EVENT="deployment_protection_rule", HTTP_X_GITHUB_DELIVERY=self.delivery)

    def queue_status(self):
        with contextlib.closing(sqlite3.connect(self.store.path)) as database:
            return database.execute("SELECT status FROM deliveries").fetchone()[0]

    def test_signed_delivery_and_exact_preflight_produce_one_evidence_file(self):
        self.assertEqual(self.submit(), "202 Accepted")
        self.assertEqual(self.webhook(signed=False), "400 Bad Request")
        self.assertEqual(self.webhook(), "202 Accepted")
        self.assertTrue(self.ingress.process_one())
        self.assertEqual(self.queue_status(), "awaiting_reconciliation")
        output = self.evaluator.result_path.read_text()
        evidence = json.loads(output)
        self.assertEqual((evidence["run_id"], evidence["attempt"], evidence["deployment_id"]), (10, 1, 11))
        self.assertEqual(
            tuple(evidence[key] for key in ("preflight_job_id", "preflight_check_run_id",
                                           "protected_job_id", "protected_check_run_id")),
            (20, 100, 21, 101),
        )
        self.assertNotIn("synthetic-authenticated-token", output)
        self.assertNotIn(self.secret.decode(), output)
        self.assertEqual(self.reads.count(self.variable_key), 2)
        self.assertFalse(self.ingress.process_one())

    def test_missing_preflight_denied(self):
        self.assertEqual(self.webhook(), "202 Accepted")
        self.assertTrue(self.ingress.process_one())
        self.assertEqual(self.queue_status(), "needs_reconciliation")
        self.assertFalse(self.evaluator.result_path.exists())

    def test_signed_out_of_scope_claims_do_not_request_a_reader_lease(self):
        self.graph.reader_factory = mock.Mock(side_effect=AssertionError("Unexpected reader lease"))
        valid = self.validate("synthetic-authenticated-token", "https://token.actions.githubusercontent.com",
                              fixture.AUDIENCE)
        for field, value in (("repository_id", "999"), ("workflow_ref", "different"),
                             ("ref", "refs/heads/other"), ("ref_type", "tag"),
                             ("event_name", "workflow_run"), ("run_attempt", "2")):
            with self.subTest(field=field):
                self.graph.validator = mock.Mock(return_value={**valid, field: value})
                self.assertEqual(self.submit(), "403 Forbidden")
                self.graph.reader_factory.assert_not_called()

    def test_opt_in_revoked_between_reads_denied(self):
        self.revoke_opt_in = True
        self.assertEqual(self.submit(), "202 Accepted")
        self.assertEqual(self.webhook(), "202 Accepted")
        self.assertTrue(self.ingress.process_one())
        self.assertEqual(self.queue_status(), "needs_reconciliation")
        self.assertFalse(self.evaluator.result_path.exists())

    def test_wrong_rule_app_denied(self):
        self.assertEqual(self.submit(), "202 Accepted")
        self.responses["/environments/release/deployment_protection_rules/3"]["app"]["id"] = 99
        self.assertEqual(self.webhook(), "202 Accepted")
        self.assertTrue(self.ingress.process_one())
        self.assertEqual(self.queue_status(), "needs_reconciliation")
        self.assertFalse(self.evaluator.result_path.exists())

    def test_extra_job_denied(self):
        first, second = self.jobs.jobs
        extra = self.job(22, "Unexpected job", 102, "waiting", None)
        self.assertEqual(self.submit(), "202 Accepted")
        self.jobs = replace(self.jobs, jobs=(first, second, extra), total_count=3)
        self.assertEqual(self.webhook(), "202 Accepted")
        self.assertTrue(self.ingress.process_one())
        self.assertEqual(self.queue_status(), "needs_reconciliation")
        self.assertFalse(self.evaluator.result_path.exists())

    def test_rejected_installation_token_is_revoked_on_explicit_transport(self):
        app = mock.Mock()
        app.post.return_value = {
            "token": "synthetic-installation-token",
            "repositories": [{"id": fixture.REPOSITORY_ID}],
            "permissions": {"actions": "write"},
        }
        opener = mock.MagicMock()
        response = opener.open.return_value.__enter__.return_value
        response.status = 204
        response.read.return_value = b""
        with self.assertRaises(app_host.HostError):
            app_host._scoped_installation_client(self.settings.policy_config(), app, 7,
                                                  {"actions": "read"}, opener=opener)
        request = opener.open.call_args.args[0]
        self.assertEqual(request.get_method(), "DELETE")
        self.assertEqual(request.full_url, fixture.API_ORIGIN + "/installation/token")
        self.assertEqual(request.get_header("Authorization"), "Bearer synthetic-installation-token")


if __name__ == "__main__":
    unittest.main()
