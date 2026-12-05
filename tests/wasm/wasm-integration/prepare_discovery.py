#!/usr/bin/env python3
"""Prepare isolated projects with neutral tinygo artifacts and staged skill links."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil

WORKSPACE = Path(__file__).resolve().parents[3]
TINYGO = WORKSPACE / "content/skills/wasm-engineering/examples/tinygo"
SKILLS = WORKSPACE / "content/skills"
RAW = {
    "main.go": "53a19dcaedf8ddb7b1b7036ac51fbe0512a70d326b9ccfe4ee7032fb98627162",
    "package.json": "1d520f8ba61a67e2a981be304c70834c0aacb51f6ba42f265a604dc0e270a0bf",
    "package-lock.json": "745393fe61ece46140136c65f372a2a26ac7fc9d5510261d1dad5b17db8964d4",
    "wrangler.jsonc": "21d0bb79a58a64dfbe728141e12d787187b3401b764b3d0dc7db7a5455cf9ecd",
    "build/main.wasm": "f6f70b25da87680b0a5f548c19af01fe541d65dee511fb4cd8360c7128b2d7c8",
    "build/wasm_exec.js": "83ff131e74f563ea235f433153f213c23de42b7a80af01142411cb163a7ffb45",
}
FILES = {
    "positive": ("package.json", "package-lock.json", "wrangler.jsonc", "build/main.wasm", "build/wasm_exec.js"),
    "nearby": ("main.go", "package-lock.json"),
    "family": ("main.go", "package.json", "package-lock.json", "wrangler.jsonc"),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New private root for the three projects")
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir()
    evidence = {}
    for case, names in FILES.items():
        project = root / case
        staged = project / ".agents/skills"
        staged.mkdir(parents=True)
        for skill in sorted(SKILLS.iterdir()):
            if skill.name.startswith("wasm-") and skill.name != "wasm-engineering" and (skill / "SKILL.md").is_file():
                (staged / skill.name).symlink_to(skill, target_is_directory=True)
        integration = staged / "wasm-integration"
        entry = (integration / "SKILL.md").read_text()
        links = {}
        for target in re.findall(r"\]\(([^)#]+)\)", entry):
            expected = "content/skills/wasm-engineering/docs/refs/" + target.removeprefix("docs/refs/") if target.startswith("docs/refs/") else "content/skills/wasm-engineering/" + target
            resolved = (integration / target).resolve(strict=True)
            if resolved != WORKSPACE / expected or not resolved.is_file():
                raise ValueError(f"{target}: unexpected staged destination {resolved}")
            links[target] = str(resolved)
        hashes = {}
        for name in names:
            source = TINYGO / name
            digest = hashlib.sha256(source.read_bytes()).hexdigest()
            if digest != RAW[name]:
                raise ValueError(f"{name}: unexpected SHA-256 {digest}")
            target = project / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            hashes[name] = digest
        if case == "positive":
            source = Path(__file__).with_name("fixtures") / "worker-stub.ts"
            shutil.copyfile(source, project / "worker.ts")
            hashes["worker.ts"] = hashlib.sha256(source.read_bytes()).hexdigest()
        evidence[case] = {"project": str(project), "staged": sorted(p.name for p in staged.iterdir()), "links": links, "inputs": hashes}
    print(json.dumps(evidence, indent=2))


if __name__ == "__main__":
    main()
