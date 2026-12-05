"""Check standalone Wasm skills and the plugin bundle."""

from html.parser import HTMLParser
import json
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
import sys
import unittest
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "packages/tools/wasm"))

from package_skill import BOOK_PREPROCESSOR, SKILLS, VERIFIER_TOOLS, assemble


class Links(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.hrefs = set()
        self.feed(path.read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attrs):
        if tag == "a" and (href := dict(attrs).get("href")):
            self.hrefs.add(href)


class WasmSkillLayout(unittest.TestCase):
    def test_catalog_and_exports(self):
        discovered = ROOT / ".agents/skills"
        self.assertEqual(sorted(path.name for path in discovered.glob("wasm-*")), list(SKILLS))
        self.assertFalse((ROOT / "wasm-engineering").exists())
        catalog = ROOT / "content/skills/wasm"
        self.assertEqual(
            sorted(path.name for path in catalog.iterdir() if path.is_dir()),
            [name.removeprefix("wasm-") for name in SKILLS],
        )
        with TemporaryDirectory() as temporary:
            output = Path(temporary)
            for name in SKILLS:
                with self.subTest(skill=name):
                    source = catalog / name.removeprefix("wasm-")
                    self.assertEqual((discovered / name).resolve(strict=True), source)
                    package = assemble(name, output)
                    self.assertEqual(package.name, name)
                    for relative in (
                        "AGENTS.md", "README.md", "SKILL.md", ".justfile", "docs/book.toml",
                        "docs/refs/index.md",
                        "docs/refs/SUMMARY.md", "docs/reports/README.md", "docs/reports/case.json",
                    ):
                        self.assertEqual((package / relative).read_bytes(), (source / relative).read_bytes())
                    self.assertFalse(any(path.is_symlink() for path in package.rglob("*")))
                    self.assertFalse((package / "docs/.cache").exists())
                    helpers = sorted(path.name for path in (package / "tools/shared").glob("*.py"))
                    fixture = package / "assets/examples/worker-security/signed"
                    expected = [BOOK_PREPROCESSOR]
                    if fixture.is_dir():
                        expected.extend(VERIFIER_TOOLS)
                    self.assertEqual(helpers, sorted(expected))

    def test_plugin_matches_standalone_exports(self):
        plugin = ROOT / "content/plugins/wasm-engineering"
        claude = json.loads((plugin / ".claude-plugin/plugin.json").read_text())
        portable = json.loads((plugin / "plugin.json").read_text())
        marketplace = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())
        entry = next(item for item in marketplace["plugins"] if item["name"] == plugin.name)
        self.assertEqual(ROOT / entry["source"], plugin)
        self.assertEqual({key: value for key, value in entry.items() if key != "source"}, claude)
        self.assertEqual(
            portable.pop("$schema"), "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
        )
        self.assertEqual(portable, claude)
        self.assertEqual((plugin / "LICENSE").read_bytes(), (ROOT / "LICENSE").read_bytes())

        skills = plugin / "skills"
        self.assertEqual(sorted(path.name for path in skills.iterdir()), list(SKILLS))
        with TemporaryDirectory() as temporary:
            for name in SKILLS:
                with self.subTest(skill=name):
                    export = assemble(name, Path(temporary))
                    bundled = skills / name
                    self.assertFalse(bundled.is_symlink())
                    for source in export.rglob("*"):
                        if source.is_file():
                            relative = source.relative_to(export)
                            target = bundled / relative
                            self.assertTrue(target.resolve().is_relative_to(bundled), relative)
                            self.assertEqual(target.read_bytes(), source.read_bytes(), relative)


    @unittest.skipUnless(shutil.which("mdbook"), "mdBook is required to test generated links")
    def test_example_links_in_standalone_books(self):
        with TemporaryDirectory() as temporary:
            workspace = Path(temporary).resolve()
            matched = 0
            for name in SKILLS:
                with self.subTest(skill=name):
                    package = assemble(name, workspace / "packages")
                    refs = package / "docs/refs"
                    output = workspace / "books" / name
                    subprocess.run(
                        ["mdbook", "build", str(package / "docs"), "--dest-dir", str(output)],
                        check=True, capture_output=True,
                    )
                    for guide in refs.rglob("*.md"):
                        markdown = guide.read_text(encoding="utf-8")
                        example_links = re.findall(r"\]\(((?:\.\./)+assets/examples/[^)]+\.md)\)", markdown)
                        if not example_links:
                            continue
                        page = output / guide.relative_to(refs).with_suffix(".html")
                        hrefs = Links(page).hrefs
                        rendered = {
                            (page.parent / unquote(url.path)).resolve()
                            for url in map(urlsplit, hrefs)
                            if url.path and not url.scheme and not url.netloc
                        }
                        for link in example_links:
                            source = (guide.parent / link).resolve()
                            self.assertTrue(source.is_file(), link)
                            relative = source.relative_to(package / "assets/examples")
                            if relative.name.lower() == "readme.md":
                                relative = relative.with_name("index.md")
                            target = output / "examples" / relative.with_suffix(".html")
                            self.assertIn(target, rendered)
                            self.assertTrue(target.is_file())
                            self.assertNotIn(link.replace(".md", ".html"), hrefs)
                            matched += 1
            self.assertGreater(matched, 0)


if __name__ == "__main__":
    unittest.main()
