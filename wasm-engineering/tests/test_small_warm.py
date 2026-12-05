"""Check the evidence joins, attribution boundaries and frozen block schedule."""

import sys
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import small_warm as study
from sources import read_json


class SmallWarmTests(unittest.TestCase):
    def test_schedule_balances_each_version_and_block(self):
        plan = read_json(study.PLAN)
        self.assertEqual(plan["blocks"], 8)
        first_by_twin = [[], []]
        ids = set()
        for b in range(plan["blocks"]):
            rows = list(study.schedule(plan, b))
            first_by_twin[b % 2].append(rows[0]["mode"])
            self.assertEqual([r["phase"] for r in rows[:4]], ["first", "warmup", "warmup", "warmup"])
            pairs = list(zip(rows[4::2], rows[5::2], strict=True))
            self.assertEqual([a["mode"] for a, _ in pairs].count("skip"), 4)
            for a, k in pairs:
                self.assertEqual(a["pair"], k["pair"])
                self.assertEqual({a["mode"], k["mode"]}, {"scan", "skip"})
            ids.update(r["request_id"] for r in rows)
        self.assertEqual(len(ids), 160)
        self.assertEqual([arms.count("scan") for arms in first_by_twin], [2, 2])

    def test_crossing_attribution_and_scopes(self):
        def make(a, b, c):
            return {
                "latency_ms": max(250, a + b + c + 1),
                "request_id": "trial",
                "mode": "scan",
                "proxy": {
                    "trial": "trial",
                    "mode": "scan",
                    "status": 200,
                    "response_bytes": 150,
                    "prepare_ns": a * 10**6,
                    "fetch_headers_ns": b * 10**6,
                    "drain_ns": c * 10**6,
                    "upstream_ns": (b + c) * 10**6,
                    "total_ns": (a + b + c) * 10**6,
                },
            }

        for lengths, expected in [
            ((2, 205, 1), "fetch_headers"),
            ((2, 3, 209), "drain"),
            ((202, 2, 3), "prepare"),
            ((1, 190, 11), "upstream_round_trip"),
            ((30, 160, 15), "proxy_total"),
            ((25, 60, 16), "client_envelope_only"),
            ((0, 200, 0), "client_envelope_only"),
        ]:
            self.assertEqual(study.narrowest(make(*lengths), 200), [expected])
        r = make(1, 100, 5)
        r["proxy"]["upstream_ns"] += 1
        with self.assertRaisesRegex(RuntimeError, "arithmetic"):
            study.spans(r)
        r = make(4, 200, 0)
        r["latency_ms"] = 100
        with self.assertRaisesRegex(RuntimeError, "enclosing"):
            study.spans(r)

    def test_recorded_receipt_and_negative_controls(self):
        path = ROOT / "reports/worker-p0/hosted-small-warm.json"
        with redirect_stdout(StringIO()):
            study.verify(path)
        rec = read_json(path)
        for scope, key, value in [
            ("proxy", "trial", "another-trial"),
            ("trace", "version", "another-version"),
            ("proxy", "mode", "invalid"),
            ("trace", "cpu_ms", -1),
        ]:
            wrong = deepcopy(rec)
            wrong["blocks"][0][4][scope][key] = value
            with self.assertRaises(RuntimeError):
                study.analyze(wrong)
        rec["blocks"][2].pop()
        with self.assertRaisesRegex(RuntimeError, "scheduled trial"):
            study.analyze(rec)
