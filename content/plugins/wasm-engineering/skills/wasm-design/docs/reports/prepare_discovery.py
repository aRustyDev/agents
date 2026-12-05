"""Create a clean Codex probe with ordinary skill discovery and neutral inputs."""

import argparse
from hashlib import sha256
from pathlib import Path
import shutil

QA = Path(__file__).resolve().parent
SKILLS = QA.parents[5] / ".agents/skills"

def prepare(project, fixture, guest, dependencies):
    skills = project / ".agents/skills"
    skills.mkdir(parents=True)
    for candidate in sorted(SKILLS.glob("wasm-*")):
        if (candidate / "SKILL.md").is_file():
            (skills / candidate.name).symlink_to(candidate.resolve(), target_is_directory=True)

    raw = QA / "fixtures"
    if fixture == "positive":
        shutil.copyfile(raw / "design-input.md", project / "requirements.md")
        return

    for name in ("boundary-v1.md", "vectors-v1.json", "loader.ts", "worker.ts",
                 "wrangler.jsonc", "package.json", "package-lock.json"):
        shutil.copyfile(raw / name, project / name)
    shutil.copyfile(guest, project / "guest.wasm")
    if dependencies:
        shutil.copytree(dependencies, project / "node_modules", symlinks=True)
    print(f"guest.wasm SHA-256 {sha256(guest.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", choices=("positive", "nearby"))
    parser.add_argument("project", type=Path)
    parser.add_argument("--guest", type=Path)
    parser.add_argument("--node-modules", type=Path)
    args = parser.parse_args()
    if args.fixture == "nearby" and not args.guest:
        parser.error("the nearby fixture requires --guest")
    prepare(args.project.resolve(), args.fixture, args.guest, args.node_modules)
