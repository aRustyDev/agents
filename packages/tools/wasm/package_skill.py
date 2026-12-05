"""Assemble a portable Wasm skill with only its required shared tools."""

import argparse
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from layout import CHECKOUT, PACKAGE

SKILLS = tuple("wasm-" + role for role in (
    "artifacts", "build", "debugging", "deploy", "design", "integration",
    "reference", "security", "testing", "toolchain", "tuning",
))
# Guest-capabilities is reachable from several roles. They share the same
# small verifier chain and each carries the matching public example.
VERIFIER_TOOLS = (
    "ci_provenance.py", "examples.py", "layout.py", "signed_worker.py",
    "sources.py", "wasm_provenance.py", "worker_scenarios.py",
)


def assemble(name, output):
    if name not in SKILLS:
        raise ValueError(f"Unknown Wasm skill: {name}")
    source = CHECKOUT / "content/skills/wasm" / name
    destination = output / name
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    for path in source.rglob("*"):
        if path.is_symlink():
            raise ValueError(f"Skill asset must be local: {path}")
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".wasm-skill-", dir=output) as staging:
        candidate = Path(staging) / name
        shutil.copytree(source, candidate, ignore=shutil.ignore_patterns(
            "__pycache__", "node_modules", ".cache", ".venv", ".wrangler",
        ))
        if (candidate / "assets/examples/worker-security/signed").is_dir():
            bundled = candidate / "tools/shared"
            bundled.mkdir(parents=True, exist_ok=True)
            for helper in VERIFIER_TOOLS:
                shutil.copy2(PACKAGE / helper, bundled / helper)
        candidate.rename(destination)
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill", choices=SKILLS)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(assemble(args.skill, args.output.resolve()))


if __name__ == "__main__":
    main()
