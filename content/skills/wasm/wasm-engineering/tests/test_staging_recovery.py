"""Offline controls for the staging handoff, control-plane recovery, and tail matching."""
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from hosted_rollback import active, run_sequence, tail_event, validate_inputs, validate_target
from staging_rollback import LOCAL, MARKER


class StagingTests(unittest.TestCase):
    def exercise(self, failure=None):
        state = {"active": "original", "switches": [], "rollbacks": [], "journal": [], "migrations": []}

        def switch(version):
            state["switches"].append(version)
            state["active"] = version
            if version == "id-B" and failure == "lost-response":
                raise RuntimeError("lost response")

        def rollback(version):
            state["rollbacks"].append(version)
            state["active"] = version

        def probe(label, step):
            if failure == step:
                raise RuntimeError(step)
            if failure == "external-deployment" and label == "B":
                state["active"] = "someone-else"
                raise RuntimeError("external change")
            return {"step": step}

        def status():
            return {"id": "deployment", "versions": [{"version_id": state["active"], "percentage": 100}]}

        def run():
            run_sequence("original", lambda label: "id-" + label, switch, rollback, status, probe,
                         state["migrations"].append, lambda j: state["journal"].append(copy.deepcopy(j)))
        if failure:
            with self.assertRaises(RuntimeError):
                run()
        else:
            run()
        return state

    def test_recorded_matrix_and_rollback(self):
        base = ROOT / "reports/worker-p0"
        matrix = json.loads((base / "go-upgrades.json").read_text())
        self.assertEqual(set(matrix["rows"]), {"go", "tinygo"})
        for family, rows in matrix["rows"].items():
            self.assertEqual(len({row["compiler"] for row in rows}), 2)
            for row in rows:
                cases = row["wrangler_cases"]
                self.assertEqual([c["toolchain"]["wrangler"] for c in cases], ["4.169.0", "4.170.0"])
                for case in cases:
                    self.assertEqual(case["requests"], [{"status": 200, "body": "42"}] * 3)
                    self.assertIn(row["artifact"]["sha256"], case["payload"].values())
            control = matrix["wrong_family_controls"][family]
            self.assertEqual((control["phase"], control["status"]), ("instantiate", 422))
            self.assertTrue(control["missing"])
        receipt = json.loads((base / "staging-rollback-local.json").read_text())
        self.assertTrue(receipt["passed"] and receipt["staging_config_dry_runs_matched"])
        self.assertNotEqual(receipt["inputs"]["A"]["index_bg.wasm"], receipt["inputs"]["B"]["index_bg.wasm"])
        first, candidate, restored = receipt["observations"]
        self.assertEqual((first["status"], candidate["status"], restored["status"]), (200, 500, 200))
        self.assertEqual(first["identity"], restored["identity"])
        self.assertEqual(candidate["request_id"], receipt["correlated_event"]["request_id"])
        self.assertEqual(restored["record"]["value"], receipt["d1_after_rollback"]["value"])
        self.assertEqual(receipt["d1_after_rollback"]["writer"], "B")

    def test_hosted_rehearsal_evidence(self):
        reports = ROOT / "reports/worker-p0"
        run = json.loads((reports / "hosted-staging-rollback.json").read_text())
        provision = json.loads((reports / "staging-provision.json").read_text())
        lock = json.loads((ROOT / "tests/.results.lock.json").read_text())
        self.assertTrue(run["passed"])
        self.assertEqual(run["target"], provision["target"])
        self.assertEqual(provision["initial_d1_user_tables"], [])
        self.assertEqual(provision["bootstrap_version"], run["previous_version"])
        self.assertEqual(run["target"]["probe_transport"], "remote-service-binding")
        initial, candidate, restored = run["steps"]
        self.assertEqual(len({s["deployment_id"] for s in run["steps"]}), 3)
        for label, step, status in zip("ABA", run["steps"], (200, 500, 200)):
            self.assertEqual((step["version_id"], step["percentage"], step["status"]),
                             (run["versions"][label], 100, status))
            self.assertEqual(step["identity"]["wasm_sha256"], run["inputs"][label]["index_bg.wasm"])
            self.assertEqual(run["uploaded_settings"][label]["database_id"], run["target"]["database_id"])
        self.assertNotEqual(initial["identity"]["wasm_sha256"], candidate["identity"]["wasm_sha256"])
        self.assertEqual(candidate["tail_event"]["request_id"], candidate["request_id"])
        self.assertEqual(candidate["tail_event"]["wasm_sha256"], candidate["identity"]["wasm_sha256"])
        final = provision["final_readback"]
        self.assertEqual((final["deployment_id"], final["active_version_id"], final["percentage"]),
                         (restored["deployment_id"], initial["version_id"], 100))
        self.assertEqual(restored["record"], candidate["record"])
        self.assertEqual(final["d1_record"], restored["d1_after_rollback"])
        self.assertEqual((final["d1_record"]["value"], final["d1_record"]["writer"]),
                         (candidate["record"]["value"], "B"))
        self.assertEqual([m["name"] for m in final["d1_migrations"]], ["0001_records.sql", "0002_record_writer.sql"])
        self.assertEqual(lock["hosted_rehearsal_handoffs"][-1]["status"], "passed-hosted")

    def test_all_phases(self):
        s = self.exercise()
        self.assertEqual(s["migrations"], ["A", "B"])
        self.assertEqual(s["switches"], ["id-A", "id-B"])
        self.assertEqual(s["rollbacks"], ["id-A"])
        self.assertEqual([row["step"] for row in s["journal"][-1]["steps"]], ["initial", "candidate", "restored"])
        self.assertTrue(s["journal"][-1]["passed"])

    def test_failed_promotion_recovers_last_verified_version(self):
        for failure, expected in (("initial", "original"), ("candidate", "id-A"), ("lost-response", "id-A")):
            with self.subTest(failure=failure):
                s = self.exercise(failure)
                self.assertEqual(s["active"], expected)
                self.assertFalse(s["journal"][-1]["passed"])

    def test_preserves_concurrent_traffic_change(self):
        self.assertEqual(self.exercise("external-deployment")["rollbacks"], [])
        with self.assertRaises(RuntimeError):
            active({"versions": [{"version_id": "id-A", "percentage": 50}]})

    def test_target_binding_and_approval(self):
        target = {**LOCAL, "account_id": "a"*32, "previous_version": LOCAL["database_id"], "hostname": "test.example.com"}
        validate_target(target, target["worker"])
        private = {k: v for k, v in target.items() if k != "hostname"}
        validate_target({**private, "probe_transport": "remote-service-binding"}, target["worker"])
        with self.assertRaisesRegex(RuntimeError, "transport"):
            validate_target({**private, "probe_transport": "local"}, target["worker"])
        for changes, approved in (({}, "other-staging"), ({"database":"live"}, target["worker"]),
                                  ({"hostname":"test.example.com/path"}, target["worker"])):
            with self.assertRaises(RuntimeError):
                validate_target({**target, **changes}, approved)

    def test_schema_checkpoint(self):
        baseline = {"migrations/0001_records.sql": "unexpected-sql"}
        with patch("hosted_rollback.versions", return_value={"wrangler":"4.170.0"}), \
             patch("hosted_rollback.file_hashes", return_value=baseline):
            with self.assertRaisesRegex(RuntimeError, "migration recovery review"):
                validate_inputs(Path("."), {"passed": True, "scenario":"staging-rollback-local",
                                "toolchain":{"wrangler":"4.170.0"}, "inputs":{"A": baseline}}, "wrangler", {})

    def test_tail_can_arrive_in_chunks(self):
        event = {"request_id": "candidate", "release": "B"}
        line = json.dumps({"logs":[{"message":[MARKER + json.dumps(event)]}]}, indent=2)
        self.assertIsNone(tail_event(line[:-1], "candidate"))
        self.assertIsNone(tail_event(line, "another-request"))
        self.assertEqual(tail_event('{}\n' + line, "candidate"), event)
