"""Check the workflow review's navigation and locked evidence."""

from hashlib import sha256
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


if __name__ == "__main__":
    unittest.main()
