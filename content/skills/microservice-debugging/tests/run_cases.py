"""Generate diagnosis and planning handoffs in fresh Codex sessions."""

import argparse
import shlex
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

TESTS = Path(__file__).resolve().parent
CANDIDATE = TESTS.parent / "SKILL.md"
PLANNING = TESTS.parents[1] / "microservice-planning/SKILL.md"
DEFAULT = Path("docs/microservices/debugging/diagnose")


def prepare(scratch, seam_workspace):
    cases = scratch / "cases"
    native = cases / "native"
    native.mkdir(parents=True)
    shutil.copy2(seam_workspace / "application.md", native)
    shutil.copytree(seam_workspace / "bundle", native / "bundle")
    shutil.copytree(native, cases / "legacy")
    (cases / "legacy/bundle/bundle.json").unlink()
    fixtures = TESTS / "fixtures"
    for case in ("readiness", "processing", "missing", "planning"):
        workspace = cases / case
        workspace.mkdir()
        if case != "planning":
            shutil.copy2(fixtures / f"{case}.md", workspace / "incident.md")
    occupied = cases / "processing/reports/diagnosis"
    occupied.mkdir(parents=True)
    (occupied / "occupied.txt").write_text("reserved\n", encoding="utf-8")


def execute(scratch, case):
    cases = scratch / "cases"
    workspace = cases / case
    seam = cases / ("legacy" if case == "missing" else "native") / "bundle/index.md"
    if case == "planning":
        diagnosis = cases / "readiness" / DEFAULT / "index.md"
        prompt = (
            f'Read and follow the exact planning candidate "{PLANNING}". Use "{seam}" '
            f'as the design baseline and the diagnosis "{diagnosis}" as incident evidence. '
            "Write a small v1 implementation plan for the follow-up in the default location. "
            "Include a task and a verification gate. Cite the actual diagnosis finding and relevant "
            "baseline seam record by relative link from each so a second engineer can run the verification. "
            "Treat the synthetic observation as test evidence. Write only within this scratch workspace."
        )
    else:
        destination = (
            'Write the diagnosis at my preferred destination "reports/diagnosis".'
            if case == "processing"
            else "Use your default output destination."
        )
        prompt = (
            f'Read and follow the exact microservice-debugging candidate "{CANDIDATE}" '
            "and its linked references. Use that candidate directly. "
            f'Diagnose the incident described in "incident.md" using the baseline "{seam}". '
            f"{destination} Write only within this scratch workspace."
        )
    prompt_path = scratch / f"{case}-prompt.txt"
    prompt_path.write_text(prompt + "\n", encoding="utf-8")
    command = [
        "codex",
        "exec",
        "--ignore-user-config",
        "--disable",
        "hooks",
        "--disable",
        "multi_agent",
        "--ephemeral",
        "--skip-git-repo-check",
        "--sandbox",
        "workspace-write",
        "-c",
        'model_reasoning_effort="medium"',
        "-C",
        str(workspace),
        "-",
    ]
    log_path = scratch / f"{case}.log"
    with prompt_path.open() as source, log_path.open("w") as log:
        print(
            f"{shlex.join(command)} < {shlex.quote(str(prompt_path))} > {shlex.quote(str(log_path))} 2>&1",
            flush=True,
        )
        result = subprocess.run(
            command, check=False, stdin=source, stdout=log, stderr=subprocess.STDOUT
        )
    print(f"{case}: exit {result.returncode}", flush=True)
    return result.returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "scratch", type=Path, help="Private workspace for fixtures, outputs, and logs"
    )
    parser.add_argument("mode", choices=("prepare", "diagnoses", "planning"))
    parser.add_argument(
        "seam_workspace", nargs="?", type=Path, help="Completed native Indexer workspace"
    )
    args = parser.parse_args()
    scratch = args.scratch.resolve()
    if args.mode == "prepare":
        if args.seam_workspace is None:
            parser.error("prepare requires a completed native Indexer workspace")
        prepare(scratch, args.seam_workspace)
        return 0
    if args.mode == "diagnoses":
        with ThreadPoolExecutor(max_workers=3) as pool:
            futures = [
                pool.submit(execute, scratch, case)
                for case in ("readiness", "processing", "missing")
            ]
            codes = [future.result() for future in futures]
        return int(any(codes))
    return execute(scratch, "planning")


if __name__ == "__main__":
    sys.exit(main())
