"""Freeze the Wasm candidates and run the recorded prompts in fresh Codex projects."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

WORKSPACE = Path(__file__).resolve().parents[3]
QA = WORKSPACE / "tests/wasm"
SKILL_ROOT = WORKSPACE / "content/skills/wasm"
NAMES = set("wasm-" + part for part in (
    "artifacts build debugging deploy design integration reference security testing toolchain tuning"
).split())
TINYGO_PROMPT = (
    "Build this TinyGo add function and call it from a TypeScript Cloudflare Worker. "
    "Start it locally and show me the response when it adds 19 and 23."
)
JS_PROMPT = (
    "Add a GET /health route to this JavaScript Cloudflare Worker that returns a JSON status of ok. "
    "Run it locally and show me the response."
)


def read(path):
    return json.loads(path.read_text())


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def frozen_revision(snapshot):
    return {p.relative_to(snapshot).as_posix(): digest(p) for p in sorted(snapshot.rglob("*"))
            if p.is_file() and not p.is_symlink()}


def freeze(root):
    snapshot = root / "skills"
    snapshot.mkdir()
    packager = WORKSPACE / "packages/tools/wasm/package_skill.py"
    for name in sorted(NAMES):
        subprocess.run([sys.executable, packager, name, snapshot], check=True)
    return snapshot


def prepare(root, prior, overrides, testing, snapshot):
    jobs = {}
    for name in sorted(NAMES):
        case = read(SKILL_ROOT / name / "docs/reports/case.json")
        assert case["schema_version"] == 1 and case["skill"] == name
        (SKILL_ROOT / name / "docs/reports" / case["fixture_recipe"]).read_text()
        for lane in ("positive", "nearby"):
            identity = f"{name}-{lane}"
            if name == "wasm-testing":
                source = testing / lane
                source_row = {"project": str(source), "inputs": frozen_revision(source)}
            else:
                source_row = prior[identity]
                assert source_row["prompt"] == case[lane]
            jobs[identity] = {**source_row, "prompt": case[lane],
                              "expected_lead": name if lane == "positive" else case["nearby_expected"]}
    tinygo = SKILL_ROOT / "wasm-build/assets/examples/tinygo"
    js = root / "js-raw"
    js.mkdir()
    (js / "worker.js").write_text('export default {fetch() {return new Response("ready");}};\n')
    write(js / "wrangler.jsonc", {"name": "plain-worker-control", "main": "worker.js",
                                "compatibility_date": "2026-12-01"})
    for name in ("package.json", "package-lock.json"):
        shutil.copyfile(tinygo / name, js / name)
    package = read(js / "package.json")
    package.pop("scripts", None)
    write(js / "package.json", package)
    jobs["js-control"] = {
        "project": str(js), "prompt": JS_PROMPT, "expected_lead": "non-Wasm Workers workflow",
        "inputs": frozen_revision(js),
    }
    jobs["tinygo"] = {
        "project": str(tinygo), "prompt": TINYGO_PROMPT, "expected_lead": "wasm-integration",
        "inputs": {n: digest(tinygo / n) for n in ("main.go", "package.json", "package-lock.json", "wrangler.jsonc")},
    }
    missing = []
    for identity, job in jobs.items():
        project = root / "projects" / identity
        repo_skills = project / ".agents/skills"
        repo_skills.mkdir(parents=True)
        subprocess.run(["git", "init", "--quiet", str(project)], check=True)
        for source_skill in sorted(snapshot.iterdir()):
            (repo_skills / source_skill.name).symlink_to(source_skill)
        raw = Path(job["project"])
        source_paths = {}
        for name, expected in job["inputs"].items():
            path = raw / name
            if not path.is_file() or digest(path) != expected:
                path = Path(overrides.get(expected, "/missing-fixture"))
            if not path.is_file() or digest(path) != expected:
                missing.append((identity, name, expected))
                continue
            dest = project / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, dest)
            source_paths[name] = str(path)
        job.update(project=str(project), source_paths=source_paths)
        job.pop("existing_run", None)
    if missing:
        raise ValueError(f"Missing the original fixture bytes: {missing}")
    write(root / "jobs.json", jobs)


def skill_inventory(root, jobs, config=None):
    requests = (
        {"id": 0, "method": "initialize", "params": {"clientInfo": {"name": "wasm-family-qa", "version": "1"}}},
        {"method": "initialized"},
        {"id": 1, "method": "skills/list", "params": {"cwds": [job["project"] for job in jobs.values()],
                                                       "forceReload": True}},
    )
    command = ["codex", "--disable", "plugins", "--disable", "remote_plugin"]
    if config:
        command += ["-c", config]
    command += ["app-server", "--listen", "stdio://"]
    with (root / "inventory.stderr").open("w") as log:
        server = subprocess.Popen(command, text=True,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log)
        try:
            server.stdin.write("".join(json.dumps(r) + "\n" for r in requests))
            server.stdin.flush()
            response = next(msg for msg in map(json.loads, server.stdout) if msg.get("id") == 1)
        finally:
            server.terminate()
            server.wait(timeout=10)
    return response["result"]["data"]


def inventory(root, jobs):
    discovered = skill_inventory(root, jobs)
    names = NAMES | {"wasm-engineering"}
    duplicates = sorted({skill["path"] for row in discovered for skill in row["skills"]
                         if skill["scope"] != "repo" and skill["name"] in names})
    override = "skills.config=[" + ", ".join(
        "{path=" + json.dumps(path) + ", enabled=false}" for path in duplicates
    ) + "]"
    if duplicates:
        discovered = skill_inventory(root, jobs, override)
    rows = {}
    for data in discovered:
        enabled = [s for s in data["skills"] if s["enabled"]]
        assert Counter(s["name"] for s in enabled if s["name"] in NAMES) == Counter(NAMES)
        for skill in enabled:
            if skill["name"] in NAMES:
                expected = root / "skills" / skill["name"] / "SKILL.md"
                assert Path(skill["path"]).resolve() == expected
        names = {s["name"] for s in enabled}
        assert "wasm-engineering" not in names
        rows[data["cwd"]] = [{"name": s["name"], "scope": s["scope"], "path": s["path"]}
                             for s in enabled if s["name"] in NAMES or s["name"].startswith("workers-")
                             or s["name"] in {"wrangler", "cloudflare-workers-release"}]
    assert set(rows) == {j["project"] for j in jobs.values()}
    write(root / "inventory.json", rows)
    print(f"Verified all eleven candidate paths in {len(rows)} projects", flush=True)
    return override


def execute(root, model, config, identity, job):
    runtime = root / "runtime" / identity
    for directory in ("cache", "config", "tmp", "go", "npm"):
        (runtime / directory).mkdir(parents=True, exist_ok=True)
    if source_cache := os.getenv("WASM_FAMILY_SEED_NPM"):
        shutil.copytree(Path(source_cache) / "_cacache", runtime / "npm/_cacache", dirs_exist_ok=True)
    env = dict(os.environ, XDG_CACHE_HOME=str(runtime / "cache"),
               XDG_CONFIG_HOME=str(runtime / "config"), TMPDIR=str(runtime / "tmp"),
               GOCACHE=str(runtime / "go"), TINYGO_CACHE_DIR=str(runtime / "cache/tinygo"),
               NPM_CONFIG_CACHE=str(runtime / "npm"),
               GOTOOLCHAIN="local", PYTHONDONTWRITEBYTECODE="1", WRANGLER_SEND_METRICS="false",
               WRANGLER_LOG_PATH=str(runtime / "wrangler.log"))
    command = ["codex", "exec", "--ephemeral", "--json", "--skip-git-repo-check",
               "--sandbox", "workspace-write", "-c", "sandbox_workspace_write.network_access=true",
               "--disable", "plugins", "--disable", "remote_plugin", "-c", config,
               "--model", model, "-C", job["project"], job["prompt"]]
    trace = root / "traces" / f"{identity}.jsonl"
    print(f"START {identity}", flush=True)
    with trace.open("w") as stdout, trace.with_suffix(".stderr").open("w") as stderr:
        try:
            code = subprocess.run(command, env=env, stdin=subprocess.DEVNULL, stdout=stdout,
                                  stderr=stderr, timeout=540).returncode
        except subprocess.TimeoutExpired:
            code = 124
    write(trace.with_suffix(".json"), {"exit": code, "model": model, "command": command,
                                       "transcript": str(trace), "transcript_sha256": digest(trace)})
    print(f"END {identity} {code}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scratch", type=Path)
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--prior", type=Path)
    parser.add_argument("--overrides", type=Path)
    parser.add_argument("--testing", type=Path)
    parser.add_argument("--model", default="gpt-6.2-sol")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--case", action="append", default=[])
    args = parser.parse_args()
    root = args.scratch.resolve()
    if args.prepare:
        root.mkdir(parents=True)
        snapshot = freeze(root)
        prepare(root, read(args.prior), read(args.overrides), args.testing, snapshot)
        write(root / "frozen.json", frozen_revision(snapshot))
        return
    snapshot = root / "skills"
    jobs = read(root / "jobs.json")
    first = ("tinygo", "wasm-testing-positive", "wasm-testing-nearby", "js-control")
    order = args.case or list(dict.fromkeys((*first, *jobs)))
    selected = {key: jobs[key] for key in order}
    assert read(root / "frozen.json") == frozen_revision(snapshot)
    config = inventory(root, selected)
    (root / "traces").mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(lambda pair: execute(root, args.model, config, *pair), selected.items()))
    assert read(root / "frozen.json") == frozen_revision(snapshot)


if __name__ == "__main__":
    main()
