"""Check that each catalog skill can be exported without its source checkout."""

from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "packages/tools/wasm"))

from package_skill import SKILLS, VERIFIER_TOOLS, assemble


class WasmSkillLayout(unittest.TestCase):
    def test_catalog_and_exports(self):
        discovered = ROOT / ".agents/skills"
        self.assertEqual(sorted(path.name for path in discovered.glob("wasm-*")), list(SKILLS))
        self.assertFalse((ROOT / "wasm-engineering").exists())
        self.assertFalse((ROOT / "content/skills/wasm/wasm-engineering").exists())
        with TemporaryDirectory() as temporary:
            output = Path(temporary)
            for name in SKILLS:
                with self.subTest(skill=name):
                    source = ROOT / "content/skills/wasm" / name
                    self.assertEqual((discovered / name).resolve(strict=True), source)
                    package = assemble(name, output)
                    for relative in (
                        "AGENTS.md", "README.md", "SKILL.md", "docs/refs/index.md",
                        "docs/refs/SUMMARY.md", "docs/reports/README.md", "docs/reports/case.json",
                    ):
                        self.assertEqual((package / relative).read_bytes(), (source / relative).read_bytes())
                    self.assertFalse(any(path.is_symlink() for path in package.rglob("*")))
                    helpers = sorted(path.name for path in (package / "tools/shared").glob("*.py"))
                    fixture = package / "assets/examples/worker-security/signed"
                    self.assertEqual(helpers, sorted(VERIFIER_TOOLS) if fixture.is_dir() else [])


if __name__ == "__main__":
    unittest.main()
