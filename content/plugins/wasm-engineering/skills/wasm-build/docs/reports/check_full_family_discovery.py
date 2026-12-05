#!/usr/bin/env python3
"""Run the two wasm-build discovery prompts with the full Wasm family staged."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


QA = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(QA.parent / "family"))
from observe import inspect
from run import NAMES, SHARED, digest, freeze, frozen_revision, inventory, read, write


MODEL = "gpt-6.2-sol"
UMBRELLA = "wasm-engineering"
NEARBY_INPUTS = {"build/main.wasm", "build/wasm_exec.js", "package.json", "package-lock.json", "wrangler.jsonc"}


def stage(root, snapshot):
    cases = read(QA / "case.json")
    handoff = read(QA / "handoff/receipt.json")
    fixtures = {
        "positive": (SHARED / "assets/examples/tinygo", handoff["source_files"], cases["skill"]),
        "nearby": (QA / "handoff", [item for item in handoff["files"] if item["path"] in NEARBY_INPUTS],
                   cases["nearby_expected"]),
    }
    if {item["path"] for item in fixtures["nearby"][1]} != NEARBY_INPUTS:
        raise ValueError("The nearby fixture must include the packaged reactor, glue, and Worker config")
    jobs = {}
    for case, (source, inputs, expected) in fixtures.items():
        project = root / "projects" / case
        skills = project / ".agents/skills"
        skills.mkdir(parents=True)
        for name in sorted(NAMES):
            (skills / name).symlink_to(snapshot / name, target_is_directory=True)
        for entry in inputs:
            relative = entry["path"]
            destination = project / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes((source / relative).read_bytes())
            if digest(destination) != entry["sha256"]:
                raise ValueError(f"Fixture SHA-256 mismatch for {case}: {relative}")
        jobs[case] = {
            "project": str(project), "prompt": cases[case],
            "expected_lead": expected, "raw_inputs": inputs,
        }
    return jobs


def open_files(observation, project):
    opened = {}
    for event in observation["reads"]:
        if event["command_exit"] != 0:
            continue
        for name in event["entries"]:
            path = Path(name).expanduser()
            entry = project / path
            if path.name == "SKILL.md" and entry.is_file():
                resolved = entry.resolve()
                opened.setdefault(resolved, {
                    "skill": path.parent.name, "path": str(entry), "resolved_path": str(resolved),
                    "entry_sha256": digest(entry),
                    "event": event["event"], "command": event["command"], "command_exit": 0,
                })
    return list(opened.values())


def execute(root, case, job, visible):
    project = Path(job["project"])
    runtime = root / "runtime" / case
    runtime.mkdir(parents=True)
    env = dict(os.environ, GOCACHE=str(runtime / "go-cache"), GOTOOLCHAIN="local",
               npm_config_logs_dir=str(runtime / "npm-logs"),
               WRANGLER_LOG_PATH=str(runtime / "wrangler-logs"), WRANGLER_SEND_METRICS="false")
    if "npm_config_cache" not in env and "NPM_CONFIG_CACHE" not in env:
        env["npm_config_cache"] = str(runtime / "npm-cache")
    command = ["codex", "exec", "--ephemeral", "--json", "--skip-git-repo-check",
               "--sandbox", "workspace-write", "-m", MODEL, "-C", str(project), job["prompt"]]
    trace = root / "traces" / f"{case}.jsonl"
    print(f"Running {case} discovery prompt", file=sys.stderr, flush=True)
    with trace.open("w") as stdout, trace.with_suffix(".stderr").open("w") as stderr:
        try:
            code = subprocess.run(command, cwd=project, env=env, stdin=subprocess.DEVNULL,
                                  stdout=stdout, stderr=stderr, timeout=540).returncode
        except subprocess.TimeoutExpired:
            code = 124
    run = {"exit": code, "model": MODEL, "command": command, "transcript_sha256": digest(trace)}
    write(trace.with_suffix(".json"), run)
    evidence = {**job, **run, "visible_skills": visible}
    try:
        observation = inspect(root, case, job)
    except (OSError, ValueError) as error:
        return {**evidence, "passed": False, "error": f"Reading {case} trace: {error}"}
    opened = open_files(observation, project)
    lead = next((item for item in opened if item["skill"] in NAMES or item["skill"] == UMBRELLA), None)
    expected = root / "skills" / job["expected_lead"] / "SKILL.md"
    passed = (
        code == 0 and observation["turn_completed"] and lead is not None
        and lead["resolved_path"] == str(expected)
    )
    print(f"{case} exited {code}, opened {lead['skill'] if lead else 'no Wasm skill'} first",
          file=sys.stderr, flush=True)
    return {
        **evidence, "thread_id": observation["thread_id"], "turn_completed": observation["turn_completed"],
        "observed_lead": lead, "opened_skill_files": opened, "guide_reads": observation["guides"],
        "read_events": observation["reads"], "final_response": observation["final_response"],
        "passed": passed,
        **({"stderr_tail": trace.with_suffix(".stderr").read_text()[-2000:]} if code else {}),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", type=Path, default=QA / "receipts/discovery-full-family-check.json")
    args = parser.parse_args()
    receipt = {"schema_version": 1, "family": sorted(NAMES), "cases": {}, "passed": False}
    try:
        with TemporaryDirectory(prefix="wasm-build-discovery-") as temporary:
            root = Path(temporary).resolve()
            snapshot = freeze(root)
            receipt["frozen_sha256"] = frozen_revision(snapshot)
            jobs = stage(root, snapshot)
            inventory(root, jobs)
            visible = read(root / "inventory.json")
            for entries in visible.values():
                staged = {item["name"] for item in entries if item["scope"] == "repo" and item["name"] in NAMES}
                if staged != NAMES:
                    raise ValueError("Expected all eleven staged skills to be enabled in each project")
                if not any(item["name"] == UMBRELLA and item["scope"] == "user" for item in entries):
                    raise ValueError("Expected the installed wasm-engineering umbrella to be enabled")
            (root / "traces").mkdir()
            with ThreadPoolExecutor(max_workers=2) as pool:
                tasks = {case: pool.submit(execute, root, case, job, visible[job["project"]])
                         for case, job in jobs.items()}
                for case, task in tasks.items():
                    receipt["cases"][case] = task.result()
            if frozen_revision(snapshot) != receipt["frozen_sha256"]:
                raise RuntimeError("A chat changed the frozen skill family")
            receipt["passed"] = all(case["passed"] for case in receipt["cases"].values())
    except (OSError, RuntimeError, ValueError, AssertionError, StopIteration) as error:
        receipt["error"] = str(error) or type(error).__name__
        print(receipt["error"], file=sys.stderr)
    write(args.receipt, receipt)
    print(f"QA receipt {args.receipt}", file=sys.stderr)
    return int(not receipt["passed"])


if __name__ == "__main__":
    sys.exit(main())
