"""Regression checks for the staging benchmark decision and its evidence."""
import json
from pathlib import Path
import sys
import unittest
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from hosted_hot_path import correlate, decide, distribution, LANGS, PROTOCOL, verify


class HostedHotPathTests(unittest.TestCase):
    def setUp(self):
        self.protocol = json.loads(PROTOCOL.read_text())
        self.sizes = {lang: {"raw_bytes": i + 1} for i, lang in enumerate(LANGS)}
        self.samples = []
        for block, order in enumerate(self.protocol["order"]):
            for lang in order:
                for phase, size, count in (("first", "large", 1), ("warm", "small", 8), ("warm", "large", 8)):
                    self.samples.extend({"variant": lang, "size": size, "phase": phase,
                        "matches": 1025 if size == "large" else 4, "block": block,
                        "cpu_ms": 1, "latency_ms": 100, "isolate": "fixture", "bytes": 533}
                        for _ in range(count))

    def decision(self):
        return decide(self.protocol, self.samples, self.sizes)["decision"]

    def test_floor_requires_an_absolute_cpu_gain(self):
        for row in self.samples:
            row["cpu_ms"] = 0
            if row["variant"] != "js":
                row["latency_ms"] = 75
        self.assertEqual(self.decision(), "keep JS")

    def test_eligible_ports_rank_by_cpu_latency_then_bundle_size(self):
        for row in self.samples:
            if row["variant"] in ("rust", "go") and row["size"] == "large":
                row.update(cpu_ms=0, latency_ms=88)
        self.assertEqual(self.decision(), "port to rust")
        self.sizes["go"]["raw_bytes"] = 1
        self.assertEqual(self.decision(), "port to go")
        for row in self.samples:
            if row["variant"] == "go" and row["size"] == "small":
                row["latency_ms"] = 111
        self.assertEqual(self.decision(), "port to rust")

    def test_no_qualifying_baseline_and_incomplete_block(self):
        for row in self.samples:
            row["cpu_ms"] = 12
        self.assertEqual(self.decision(), "no justified port; JS misses budget")
        self.samples.pop()
        with self.assertRaisesRegex(RuntimeError, "incomplete"):
            self.decision()

    def test_nearest_rank_with_four_first_requests(self):
        self.assertEqual(distribution([9, 4, 2, 7]), {"p50": 4, "p95": 9})

    def test_cpu_uses_trial_and_deployed_version_when_the_url_is_redacted(self):
        trace = {"logs": [{"message": ["benchmark trial round-1-go-warm-large-2"]}],
                 "event": {"request": {"url": "https://worker.internal/scan/REDACTED"}},
                 "scriptVersion": {"id": "version-go"}, "outcome": "ok",
                 "eventTimestamp": 1000, "cpuTime": 2, "wallTime": 7}
        row = {"request_id": "round-1-go-warm-large-2"}
        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "tail.json"
            path.write_text(json.dumps(trace))
            self.assertEqual(correlate(path, [row], "version-go"), [])
            self.assertEqual(row["cpu_ms"], 2)
            with self.assertRaisesRegex(RuntimeError, "wrong trace identity"):
                correlate(path, [row], "version-rust")
            del trace["cpuTime"]
            path.write_text(json.dumps(trace))
            with self.assertRaisesRegex(RuntimeError, "missing trace CPU"):
                correlate(path, [row], "version-go")

    def test_observed_hosted_receipt_replays(self):
        verify(ROOT / "reports/worker-p0/hosted-hot-path.json")
