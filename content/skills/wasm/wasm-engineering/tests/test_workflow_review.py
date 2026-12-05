"""Check the workflow review's navigation and locked evidence."""

from hashlib import sha256
from collections import Counter
import json
from pathlib import Path
import re
import unittest
from urllib.parse import unquote, urlsplit

from markdown_it import MarkdownIt


TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent
PARSER = MarkdownIt("commonmark").enable("table")
LOCK_PATH = TESTS / ".results.lock.json"


def local_links(path):
    for token in PARSER.parse(path.read_text(encoding="utf-8")):
        for child in token.children or ():
            if child.type == "link_open":
                url = urlsplit(child.attrGet("href"))
                if not url.scheme and not url.netloc and url.path:
                    yield (path.parent / unquote(url.path)).resolve()


class WorkflowReviewTests(unittest.TestCase):
    def test_taxonomy_routes_and_grades(self):
        lock = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
        self.assertEqual(lock["schema_version"], 1)
        self.assertEqual([flow["id"] for flow in lock["flows"]],
                         [f"{number:02d}" for number in range(1, 11)])
        overview = TESTS / "flows/TAXONOMY.md"
        flow_paths = sorted(path for path in overview.parent.glob("*.md") if path != overview)
        self.assertEqual([ROOT / flow["path"] for flow in lock["flows"]], flow_paths)
        self.assertTrue(set(flow_paths).issubset(local_links(overview)))
        for flow, path in zip(lock["flows"], flow_paths, strict=True):
            with self.subTest(flow=flow["id"]):
                markdown = path.read_text(encoding="utf-8")
                for heading in ("Assessed coverage", "Test", "Scoring", "Gaps and overlaps"):
                    self.assertIn(f"\n## {heading}\n", markdown)
                grades = re.findall(r"^\| [^|]+ \| (R|G|P|Gap|N/A) \|", markdown, re.M)
                self.assertTrue(grades)
                self.assertEqual([lane["grade"] for lane in flow["lanes"]], grades)
                for lane in flow["lanes"]:
                    self.assertTrue(lane["host"] and lane["artifact"] and lane["finding"])
                    self.assertTrue(lane["evidence"])
                    self.assertLessEqual(set(lane["evidence"]), set(lock["evidence"]))
        for document in [overview, *flow_paths, *(TESTS / name for name in
                         ("README.md", "AGENTS.md", "CRITERIA.md"))]:
            for path in local_links(document):
                with self.subTest(document=document.name, link=path):
                    self.assertTrue(path.is_relative_to(ROOT) and path.exists())

    def test_locked_evidence(self):
        lock = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
        for name, entry in lock["evidence"].items():
            with self.subTest(evidence=name):
                path = (ROOT / name).resolve()
                self.assertTrue(path.is_relative_to(ROOT) and path.is_file())
                self.assertEqual(sha256(path.read_bytes()).hexdigest(), entry["sha256"])
                if entry["kind"] == "p2-local-receipt":
                    receipt = json.loads(path.read_text(encoding="utf-8"))
                    self.assertTrue(receipt["passed"])
                    self.assertEqual(receipt["scenario"], path.stem)

    def test_fresh_codex_selection(self):
        lock = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
        for run in lock["codex_selection_runs"]:
            receipt = json.loads((ROOT / run["evidence"]).read_text(encoding="utf-8"))
            prompts = json.loads((ROOT / run["prompt_set"]).read_text(encoding="utf-8"))["cases"]
            self.assertEqual(len(prompts), 20)
            self.assertEqual(len({case["thread_id"] for case in run["cases"]}), len(prompts))
            self.assertEqual(run["installed_entry_sha256"], receipt["installed_entry_sha256"])
            for prompt, case, observed in zip(prompts, run["cases"], receipt["cases"], strict=True):
                self.assertEqual((prompt["flow"], prompt["role"], prompt["expected"], prompt["prompt"]),
                                 (case["flow"], case["role"], case["expected_route"], observed["prompt"]))
                self.assertEqual(case, {key: observed[key] for key in case})
                self.assertEqual(case["exact_match"], case["observed_route"] == case["expected_route"])
                self.assertTrue(any(event["path"] == case["primary_document"] and event["exit_code"] == 0
                                    for event in observed["file_reads"]))
            for role in ("positive", "nearby"):
                cases = [case for case in run["cases"] if case["role"] == role]
                self.assertEqual(run["summary"][role], {"tested": len(cases),
                                 "exact_matches": sum(case["exact_match"] for case in cases)})

    def test_installed_coverage_matrices(self):
        lock = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
        review = next(run for run in lock["review_runs"] if run["report"] == lock["latest_review"])
        receipt = json.loads((ROOT / review["selection_evidence"]).read_text())
        prompts = {(c["flow"], c["role"]): c for c in receipt["cases"]}
        discovery = review["criteria"].index("Discoverability")
        for row in review["lanes"]:
            lane = row["surfaces"]["installed"]
            self.assertEqual(lane["scores"][discovery] == 3, bool(row["route_cases"]))
            for tag in row["route_cases"]:
                fid, role = tag[:2], "positive" if tag.endswith("+") else "nearby"
                self.assertTrue(all(prompts[fid, side]["exact_match"] for side in ("positive", "nearby")))
                guide = Path(prompts[fid, role]["guide_path"])
                self.assertIn(str(guide.relative_to(review["source_snapshots"]["installed"]["root"])), lane["guidance"])
        for axis, matrix in review["coverage_matrices"].items():
            groups = {}
            for row in review["lanes"]:
                for value in (row[axis] if axis == "host" else [row[axis]]):
                    groups.setdefault(value, []).append(row["surfaces"]["installed"])
            self.assertEqual(set(groups), set(matrix))
            for group, lanes in groups.items():
                with self.subTest(axis=axis, group=group):
                    totals = matrix[group]
                    self.assertEqual(totals["lanes"], len(lanes))
                    self.assertEqual(totals["earned"], sum(lane["earned"] for lane in lanes))
                    self.assertEqual(totals["possible"], sum(lane["possible"] for lane in lanes))
                    self.assertEqual(Counter(totals["grades"]), Counter(lane["grade"] for lane in lanes))
                    self.assertEqual(totals["fresh_discovery_lanes"], sum(lane["scores"][discovery] == 3 for lane in lanes))

    def test_scored_reviews(self):
        lock = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
        for review in lock["review_runs"]:
            self.assertIn(review["report"], lock["evidence"])
            cases = review["lanes"]
            self.assertEqual(len({case["id"] for case in cases}), len(cases))
            for surface, snapshot in review["source_snapshots"].items():
                fingerprints = json.loads((ROOT / review["source_fingerprints"]).read_text())
                self.assertEqual(fingerprints[surface]["SKILL.md"], snapshot["entry_sha256"])
                earned = 0
                for flow, summaries in review["flows"].items():
                    lanes = [case["surfaces"][surface] for case in cases if case["flow"] == flow]
                    self.assertTrue(lanes)
                    for lane in lanes:
                        self.assertEqual(len(lane["scores"]), len(review["criteria"]))
                        self.assertTrue(all(0 <= score <= 3 for score in lane["scores"]))
                        self.assertEqual(sum(lane["scores"]), lane["earned"])
                        self.assertLessEqual(set(lane["observations"]), set(lock["evidence"]))
                        self.assertLessEqual(set(lane["examples"] + lane["guidance"]),
                                             set(fingerprints[surface]))
                        if lane["grade"] == "R":
                            self.assertTrue(lane["observations"])
                    points = sum(lane["earned"] for lane in lanes)
                    self.assertEqual(summaries[surface]["earned"], points)
                    self.assertEqual(summaries[surface]["possible"], 24 * len(lanes))
                    earned += points
                self.assertEqual(review["totals"][surface]["earned"], earned)
                for role in ("positive", "nearby"):
                    self.assertEqual(review["prompt_outcomes"][surface][role]["cases"], 10)


if __name__ == "__main__":
    unittest.main()
