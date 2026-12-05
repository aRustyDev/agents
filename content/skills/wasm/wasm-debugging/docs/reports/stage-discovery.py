"""Prepare two fresh Codex projects and record staged link identity."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
from urllib.parse import urlsplit

QA = Path(__file__).resolve().parent
WORKSPACE = QA.parents[5]
SHARED = WORKSPACE / "content/skills/wasm/wasm-debugging"
SKILLS = WORKSPACE / "content/skills/wasm"


def build(cwd, *args):
    subprocess.run(["wasm-tools", *args], cwd=cwd, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scratch", type=Path)
    args = parser.parse_args()
    root = args.scratch.resolve()
    positive, nearby = (root / f"chat-{name}" for name in ("positive", "nearby"))
    shutil.copytree(QA / "fixtures/worker", positive)
    nearby.mkdir()
    build(positive, "parse", str(SHARED / "assets/examples/diagnose/core.wat"), "-o", "unit.wasm")
    shutil.copyfile(positive / "unit.wasm", nearby / "sample-a.wasm")
    composition = SKILLS / "wasm-artifacts/assets/examples/secondary-hosts/composition"
    build(root, "component", "embed", str(composition / "world.wit"), "--world", "provider",
          str(composition / "provider.wat"), "-o", "provider.core.wasm")
    build(root, "component", "new", "provider.core.wasm", "-o", str(nearby / "sample-b.wasm"))

    links = {}
    inputs = {}
    candidates = sorted(p for p in SKILLS.glob("wasm-*") and (p / "SKILL.md").is_file())
    for project in (positive, nearby):
        inputs[project.name] = {
            path.name: sha256(path.read_bytes()).hexdigest()
            for path in sorted(project.iterdir()) if path.is_file()
        }
        local_skills = project / ".agents/skills"
        local_skills.mkdir(parents=True)
        for candidate in candidates:
            (local_skills / candidate.name).symlink_to(candidate, target_is_directory=True)
        skill = local_skills / "wasm-debugging"
        assert (skill / "docs/refs").resolve(strict=True) == (SHARED / "docs/refs").resolve(strict=True)
        assert (skill / "assets/examples").resolve(strict=True) == (SHARED / "assets/examples").resolve(strict=True)
        markdown = (skill / "SKILL.md").read_text()
        links[project.name] = {}
        for href in re.findall(r"\]\(([^)]+)\)", markdown):
            target = urlsplit(href)
            assert not target.scheme and not target.netloc and not target.path.startswith("/"), href
            resolved = (skill / target.path).resolve(strict=True)
            assert resolved.is_file() and resolved.is_relative_to(SHARED.resolve()), href
            links[project.name][href] = str(resolved)
    print(json.dumps({"projects": [str(positive), str(nearby)],
                      "candidate_links": [p.name for p in candidates],
                      "resolved_links": links, "raw_sha256": inputs}, indent=2))


if __name__ == "__main__":
    main()
