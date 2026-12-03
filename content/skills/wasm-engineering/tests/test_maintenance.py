from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import corpus
import sources


class CorpusTests(unittest.TestCase):
    def test_normalization_and_footnote_urls(self):
        body = "HÉLLO [World](https://example.com/) `excluded` [^s1]\n\n[^s1]: [Source](https://example.org/)\n"
        self.assertEqual(corpus.markdown(body), ["héllo", "world"])
        self.assertEqual(corpus.outbound_urls(body), ["https://example.com/", "https://example.org/"])

    def test_corrupt_metadata_fails_contract(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "wrong.md").write_text("---\ntype: Reference\nx-wasm-id: bad\nsources: bad\n---\n# Invalid\n")
            errors = [entry["error"] for entry in corpus.validate(root)["errors"]]
            self.assertIn("invalid UUID", errors)
            self.assertIn("invalid or duplicate source IDs", errors)

    def test_source_delta(self):
        base = {"id": "src-1", "url": "https://example.com", "outcome": "retrieved", "body_sha256": "same"}
        self.assertEqual(sources.summarize_changes([base], [dict(base, retrieved_at="recent")])["unchanged"], 1)
        broken = dict(base, outcome="inaccessible", http_status=404)
        self.assertEqual(sources.summarize_changes([base], [broken])["changed"][0]["changes"]["outcome"]["to"],
                         "inaccessible")
        redirect = dict(base, canonical_url="https://example.org/")
        self.assertIn("canonical_url", sources.summarize_changes([base], [redirect])["changed"][0]["changes"])

    def test_source_inventory_exact_seeds(self):
        seeds = [entry for entry in sources.inventory() if entry["origin"] == "seed"]
        self.assertEqual(len(seeds), 186)
        self.assertEqual(len({entry["id"] for entry in seeds}), 186)

    def test_pilot_graph_and_occurrences(self):
        root = sources.ROOT / "tests/pilot"
        config = root / "lore.json"
        bundle = ["--bundle", "/docs/refs"]
        graph = corpus.lore_run(config, root, "graph", *bundle)
        self.assertEqual(graph, corpus.lore_run(config, root, "graph", *bundle))
        self.assertEqual(len(graph["edges"]), 1)
        self.assertEqual(graph["edges"][0]["target"], "wasm/binary.md")
        self.assertTrue(any("missing.md" in row.get("message", "") for row in graph["diagnostics"]))
        stats = corpus.lore_run(config, root, "stats", *bundle)["stats"][0]
        self.assertEqual((stats["concepts"], stats["orphans"], stats["density"]), (2, 1, .5))
        orphan = corpus.lore_run(config, root, "orphans", *bundle)["orphans"][0]
        self.assertEqual(orphan["path"], "cloudflare/host.md")
        rows = corpus.lore_run(config, root, "backlinks", *bundle, "wasm/binary.md")["backlinks"]
        self.assertEqual([row["line"] for row in rows], [11, 12, 3])
        self.assertTrue(all(row["location"].endswith(":" + str(row["line"])) for row in rows[:2]))
        self.assertIsNone(rows[2]["location"])

    def test_unreachable_audit_fails(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "SKILL.md").write_text("# Omitted route\n")
            (root / "concept.md").write_text("---\ntype: Concept\n---\n# Unreachable\n")
            config = root / "lore.json"
            sources.write_json(config, {"docsets": {"distilled": {"paths": ["/"]}}})
            result = corpus.lore_run(config, root, "audit", "--bundle", "/", expect=(1,))
            self.assertEqual(result["unreachable"], ["concept.md"])
            self.assertFalse(result["passed"])


if __name__ == "__main__":
    unittest.main()
