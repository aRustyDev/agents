"""Stage just the raw discovery inputs and the currently available Wasm skills."""

import argparse
import json
import os
from pathlib import Path
import shutil

QA = Path(__file__).resolve().parent
SKILLS = QA.parents[2] / "content/skills"
ALTERATION = b"\n// Local byte-change control.\n"
IMPORTS = [
    {
        "module": "./arithmetic_bg.js",
        "name": "__wbindgen_init_externref_table",
        "kind": "function",
    }
]


def fixture_destination(source):
    public = source / "examples/worker-security/target.json"
    if public.is_file():
        return json.loads(public.read_text())
    historical = source / "reports/worker-p0/signed-staging-version.json"
    return json.loads(historical.read_text())["target"]


def prepare(source, projects):
    fixture = source / "examples/worker-security"
    signed = fixture / "signed"
    policy = {
        "destination": fixture_destination(source),
        "imports": IMPORTS,
        "bindings": [],
        "compatibility_date": "2026-12-01",
        "compatibility_flags": [],
    }
    for case in ("positive", "nearby"):
        project = projects / case
        staged = project / ".agents/skills"
        staged.mkdir(parents=True)
        for skill in sorted(SKILLS.glob("wasm-*")):
            if skill.name != "wasm-engineering" and (skill / "SKILL.md").is_file():
                (staged / skill.name).symlink_to(os.path.relpath(skill, staged), target_is_directory=True)

        if case == "positive":
            shutil.copytree(signed, project / "received")
            shutil.copytree(signed, project / "changed")
            with (project / "changed/modules/arithmetic.js").open("ab") as glue:
                glue.write(ALTERATION)
            receiver = project / "receiver"
            shutil.copytree(fixture / "trust", receiver)
            policy_path = receiver / "policy.json"
        else:
            shutil.copytree(signed / "modules", project / "modules")
            shutil.copyfile(signed / "manifest.json", project / "manifest.json")
            for name in ("worker.capnp", "request.mjs"):
                shutil.copyfile(QA / "fixtures" / name, project / name)
            shutil.copyfile(QA / "fixtures/wrangler.json", project / "wrangler.json")
            for name in ("package.json", "package-lock.json"):
                shutil.copyfile(source / "examples/rust-module" / name, project / name)
            policy_path = project / "approved-policy.json"
        policy_path.write_text(json.dumps(policy, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Scratch copy of installed fixture inputs")
    parser.add_argument("projects", type=Path, help="New private directory for both projects")
    args = parser.parse_args()
    args.projects.mkdir()
    prepare(args.source, args.projects)
