"""Exercise offline adoption alongside an existing standalone workflow.

The synthetic rule snapshot below is not a GitHub branch protection rule; this
checks file preservation and generated wiring, not live required-check behavior.
"""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ASSETS = Path(__file__).resolve().parents[1] / "assets"
EXAMPLE = ASSETS / "example" / ".github"


class ExistingAdoptionTests(unittest.TestCase):
    def test_independent_lane_preserves_incumbent_and_second_index_preview(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            workflows = root / ".github" / "workflows"
            workflows.mkdir(parents=True)
            incumbent = workflows / "quality.yml"
            incumbent.write_text("""name: Quality
on:
  pull_request:
  push:
    branches: [main]
permissions:
  contents: read
jobs:
  clippy:
    name: Clippy
    runs-on: ubuntu-latest
    steps:
      - run: echo fixture-clippy
""")
            # An offline snapshot is only a review artifact; no settings are applied.
            rules = root / "review-only-rules.json"
            rules.write_text(json.dumps({"branch": "main", "required": [
                {"context": "Clippy", "app_id": 15368}]}))
            index = workflows / "README.md"
            index.write_text("# Workflows\n\nHandwritten incumbent: quality.yml / Clippy.\n")
            original_incumbent = incumbent.read_bytes()
            original_rules = rules.read_bytes()
            original_index = index.read_bytes()

            shutil.copy2(EXAMPLE / "ci-lanes.json", root / ".github" / "ci-lanes.json")
            for name in ("ci.yml", "reusable-test.yml"):
                shutil.copy2(EXAMPLE / "workflows" / name, workflows / name)
            script = root / ".github" / "scripts" / "repo-init-ci.py"
            script.parent.mkdir()
            shutil.copy2(ASSETS / "repo-init-ci.py", script)
            command = [sys.executable, str(script), "index", "--lanes", ".github/ci-lanes.json",
                       "--output", ".github/workflows/README.md"]

            blocked = subprocess.run(command, cwd=root, text=True, capture_output=True)
            self.assertNotEqual(blocked.returncode, 0)
            self.assertEqual(index.read_bytes(), original_index)
            self.assertIn("resolve ownership", blocked.stderr)

            # Simulate an owner-reviewed edit that allocates a managed section.
            with index.open("a", encoding="utf-8") as output:
                output.write("\n<!-- BEGIN repo-init workflow index -->\n"
                             "<!-- END repo-init workflow index -->\n")
            first = subprocess.run(command, cwd=root, text=True, capture_output=True)
            self.assertEqual(first.returncode, 0, first.stderr)
            generated = index.read_bytes()
            self.assertIn(b"Handwritten incumbent: quality.yml / Clippy.", generated)
            self.assertEqual(incumbent.read_bytes(), original_incumbent)
            self.assertEqual(rules.read_bytes(), original_rules)

            second = subprocess.run(command, cwd=root, text=True, capture_output=True)
            self.assertEqual(second.returncode, 0, second.stderr)
            self.assertEqual(index.read_bytes(), generated)
            wiring = subprocess.run([sys.executable, str(script), "check-wiring", "--lanes",
                ".github/ci-lanes.json", "--workflow", ".github/workflows/ci.yml", "--default-branch", "main"],
                cwd=root, text=True, capture_output=True)
            self.assertEqual(wiring.returncode, 0, wiring.stderr)
            self.assertIn("name: CI gate", (workflows / "ci.yml").read_text())


if __name__ == "__main__":
    unittest.main()
