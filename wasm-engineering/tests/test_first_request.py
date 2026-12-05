"""Checks for matched-arm attribution and replay of the hosted latency investigation."""

import json
import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import first_request as study
from sources import read_json


class FirstRequestTests(unittest.TestCase):
    def test_frozen_schedule_is_counterbalanced_on_both_versions(self):
        plan = read_json(study.PLAN)
        self.assertEqual(plan["pairs"], len(plan["first_arm_by_pair"]))
        self.assertEqual(plan["pairs"], plan["epochs"] * plan["pairs_per_epoch"])
        self.assertEqual(plan["first_arm_by_pair"].count("scan"), 10)
        self.assertEqual(plan["first_arm_by_pair"].count("skip"), 10)

    def test_intervals_keep_a_zero_count_uncertain(self):
        self.assertEqual(study.wilson(0, 20), [0, 0.161125])
        self.assertEqual(study.wilson(20, 20), [0.838875, 1])
        pairs = [({"latency_ms": 401 + i}, {"latency_ms": 400}) for i in range(20)]
        result = study.paired_stats(pairs, 500)
        self.assertEqual(result["median_scan_minus_skip_ms"], 10.5)
        self.assertEqual(result["median_interval_95_ms"], [6, 15])
        self.assertEqual(result["exact_discordance_p"], 1)

    def test_scanner_attribution_requires_both_discordance_and_cpu_evidence(self):
        pairs = [({"latency_ms": 505 if i < 6 else 500}, {"latency_ms": 500}) for i in range(20)]
        paired = study.paired_stats(pairs, 500)
        self.assertEqual(paired["scan_only_misses"], 6)
        self.assertEqual(paired["skip_only_misses"], 0)
        self.assertEqual(paired["exact_discordance_p"], 0.03125)
        scan = {"over_budget": ["a"], "cpu_ms": {"p50": 3}}
        noop = {"over_budget": [], "cpu_ms": {"p50": 2}}
        self.assertIn("scanner-associated", study.assess_cause(scan, noop, paired))
        scan["cpu_ms"]["p50"] = 2
        self.assertIn("unresolved", study.assess_cause(scan, noop, paired))
        noop["over_budget"].append("b")
        self.assertIn("shared path", study.assess_cause(scan, noop, paired))

    def test_only_unauthorized_response_is_retried(self):
        with patch.object(study, "api_client") as factory:
            factory.return_value.side_effect = [RuntimeError("HTTP 401, errors [10000]"), {"id": "ok"}]
            self.assertEqual(study.staging_api()("GET", "/test"), {"id": "ok"})
            self.assertEqual(factory.call_count, 2)
        with patch.object(study, "api_client") as factory:
            factory.return_value.side_effect = RuntimeError("HTTP 503, uncertain upload")
            with self.assertRaisesRegex(RuntimeError, "503"):
                study.staging_api()("POST", "/test", {})
            self.assertEqual(factory.call_count, 1)

    def test_reused_version_needs_new_health_events(self):
        version = "twin-a"

        def health(t):
            return {
                "eventTimestamp": t,
                "scriptVersion": {"id": version},
                "event": {"request": {"url": "https://staging.internal/health"}},
            }

        with TemporaryDirectory() as tmp:
            logs = [Path(tmp) / name for name in ("one", "two")]
            for log in logs:
                log.write_text(json.dumps(health(1)) + "\n" + json.dumps(health(2)) + "\n")
            requests = []

            def call(path):
                requests.append(path)
                for log in logs:
                    with log.open("a") as f:
                        f.write(json.dumps(health(2 + len(requests))) + "\n")
                return {"status": 200}

            proc = Mock()
            proc.poll.return_value = None
            with patch.object(study.time, "sleep"):
                study.ready_tails([(proc, log) for log in logs], call, version)
            self.assertEqual(requests, ["/health", "/health"])

    def test_second_subscription_recovers_the_same_request(self):
        version = "twin-b"
        trial = "round-1-js-first-large-127"
        trace = {
            "logs": [{"message": ["benchmark trial " + trial]}],
            "scriptVersion": {"id": version},
            "outcome": "ok",
            "eventTimestamp": 1001,
            "cpuTime": 0,
            "wallTime": 7,
        }
        with TemporaryDirectory() as tmp:
            first, second = (Path(tmp) / s for s in ("one", "two"))
            first.write_text("")
            second.write_text(json.dumps(trace))
            row = {"request_id": trial}
            study.collect_events([(None, first), (None, second)], [row], version)
            self.assertEqual((row["tail_subscription"], row["cpu_ms"], row["wall_ms"]), (2, 0, 7))
            self.assertEqual(row["trace"]["version"], version)
            with self.assertRaisesRegex(RuntimeError, "invalid tail event"):
                study.collect_events([(None, second)], [row], "different-version")

    def test_pinned_scanner_reproduces_locally_checked_twin(self):
        source = study.PINNED_SOURCE.read_bytes()
        generated = study.matched_module(source)
        attempt = read_json(ROOT / "reports/worker-p0/first-request-auth-attempt.json")
        self.assertEqual(study.sha256(generated).hexdigest(), attempt["preflight"]["module_sha256"])
        with self.assertRaisesRegex(RuntimeError, "expected the tested scanner"):
            study.matched_module(source + b" ")

    def test_observed_study_and_negative_replays(self):
        path = ROOT / "reports/worker-p0/hosted-first-request.json"
        with redirect_stdout(StringIO()):
            study.verify(path)
        for cohort, key, wrong in [
            ("diagnostic", "mode", "invalid"),
            ("diagnostic", "bytes", 533),
            ("diagnostic", "version", "wrong twin"),
            ("gate_samples", "cpu_ms", -1),
        ]:
            with self.subTest(cohort=cohort, field=key):
                rec = read_json(path)
                rec[cohort][0][key] = wrong
                with self.assertRaises(RuntimeError):
                    study.analyze(rec)
        rec = read_json(path)
        rec["gate_samples"].pop()
        with self.assertRaisesRegex(RuntimeError, "incomplete"):
            study.analyze(rec)


if __name__ == "__main__":
    unittest.main()
