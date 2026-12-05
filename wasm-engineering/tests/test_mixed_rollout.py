"""Verify that mixed-release evidence cannot be credited to the wrong runtime or row."""

import sys
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import mixed_rollout as mixed
from sources import read_json


class MixedRolloutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.receipt = read_json(ROOT / "reports/worker-p0/hosted-mixed-rollout.json")

    def test_release_and_schema_evidence(self):
        with redirect_stdout(StringIO()):
            mixed.verify(self.receipt)
        with self.assertRaisesRegex(RuntimeError, "incompatible records schema"):
            mixed.schema_gate(self.receipt["schema_control"]["incompatible"])

    def test_misassigned_write_or_read(self):
        for field in ("deployment_id", "version", "trial"):
            data = deepcopy(self.receipt)
            row = next(x for x in data["trials"] if x["phase"] == "mixed-read" and x["label"] == "B")
            if field == "deployment_id":
                row[field] = data["final"]["deployment"][field]
            else:
                row["trace"][field] = "wrong"
            with self.subTest(field=field), self.assertRaises(RuntimeError):
                mixed.verify(data)
        data = deepcopy(self.receipt)
        data["restored_rows"][0]["writer"] = "B"
        with self.assertRaisesRegex(RuntimeError, "row values or writer markers"):
            mixed.verify(data)

    def test_changed_bytes_or_binding_in_flag_comparison(self):
        for field in ("modules", "bindings", "compatibility_date"):
            data = deepcopy(self.receipt)
            data["version_readbacks"]["C"][field] = None
            with self.subTest(field=field), self.assertRaisesRegex(RuntimeError, "additional package"):
                mixed.verify(data)

    def test_recovery_respects_another_deployment(self):
        baseline = {"deployment_id": "baseline", "versions": [{"version_id": "A", "percentage": 100}]}
        rec = {"versions": {"A": "A"}, "changes": [], "baseline": baseline}
        replacement = dict(baseline, deployment_id="operator")

        def api(method, path, data=None):
            self.assertEqual(method, "GET")
            return {
                "deployments": [
                    {
                        "id": replacement["deployment_id"],
                        "versions": replacement["versions"],
                        "created_on": "2026-12-03T00:00:00Z",
                    }
                ]
            }

        traffic = mixed.Traffic(api, {"account_id": "acct", "worker": "staging"}, "base", rec, lambda: None)
        with self.assertRaisesRegex(RuntimeError, "independently"):
            traffic.restore()
