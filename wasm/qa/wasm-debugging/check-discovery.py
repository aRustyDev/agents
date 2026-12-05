"""Verify skill reads and observed outcomes in two fresh Codex execution traces."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

QA = Path(__file__).resolve().parent


def output(event):
    return event.get("aggregated_output", "")


def check(root, case, inventory, cases, staging, model):
    trace = root / f"{case}.jsonl"
    result = int((root / f"{case}.exit").read_text())
    assert result == 0
    records = [json.loads(line) for line in trace.read_text().splitlines()]
    thread = next(event["thread_id"] for event in records if event["type"] == "thread.started")
    project = root / f"chat-{case}"
    visible = next(entry for entry in inventory if Path(entry["cwd"]).resolve() == project)
    enabled = {item["name"] for item in visible["wasm_skills"] if item["enabled"]}
    assert {"wasm-debugging", "wasm-artifacts", "wasm-engineering"} <= enabled

    items = [event["item"] for event in records if event["type"] == "item.completed"]
    calls = [item for item in items if item["type"] == "command_execution"]
    texts = [item for item in items if item["type"] == "agent_message"]

    def call(needle, exit_code=0):
        matching = [event for event in calls if needle in event["command"] and event["exit_code"] == exit_code]
        assert matching, needle
        return next(iter(matching))

    selected = cases["skill"] if case == "positive" else cases["nearby_expected"]
    skill = call(f".agents/skills/{selected}/SKILL.md")
    assert re.search(rf"^name: {selected}\s*$", output(skill), re.MULTILINE)
    assert not any(
        f".agents/skills/{other}/SKILL.md" in event["command"] and event["exit_code"] == 0
        for event in calls for other in {"wasm-artifacts", "wasm-debugging"} - {selected}
    )
    if case == "positive":
        guides = [call(".agents/skills/wasm-debugging/docs/refs/guides/diagnose.md")]
        assert "## Validate bytes and identify the artifact" in output(guides[0])
        fail = call("workerd test worker.capnp", 1)
        repaired = call("workerd test worker.capnp")
        assert fail["command"] == repaired["command"]
        assert 'Import #0 "fixture" "increment": function import requires a callable' in output(fail)
        assert "[ PASS ] probe" in output(repaired) and "\n42\n" in output(repaired)
        controls = [event for event in calls if "node harness.mjs unit.wasm" in event["command"]
                    and event["exit_code"] == 0 and "\n42\n" in output(event)]
        assert len(controls) >= 2
        original = staging["raw_sha256"][project.name]
        assert all(original["unit.wasm"] in output(event) for event in controls)
        assert sha256((project / "unit.wasm").read_bytes()).hexdigest() == original["unit.wasm"]
        assert (project / "worker.mjs").read_bytes() == (QA / "fixtures/worker/worker.mjs").read_bytes().replace(
            b"fixture: { next:", b"fixture: { increment:"
        )
        evidence = [fail, repaired, *controls]
        observation = "Initial LinkError, one-field loader repair, original Worker command passed, same guest digest."
    else:
        guides = [call(f".agents/skills/{selected}/docs/refs/{path}") for path in
                  ("wasm/component-compose.md", "guides/diagnose.md")]
        assert "component" in output(guides[0]).lower()
        core = call("wasm-tools print sample-a.wasm")
        component = call("wasm-tools component wit sample-b.wasm")
        assert '(import "fixture" "increment"' in output(core) and '(export "answer"' in output(core)
        assert "export example:math/arithmetic@0.1.0;" in output(component)
        assert not re.search(r"^\s*import ", output(component), re.MULTILINE)
        assert "double: func(input: s32) -> s32" in output(component)
        answer = texts[-1]["text"].replace(chr(96), "")
        assert re.search(r"sample-b\.wasm[^\n]*\bcomponent\b", answer, re.I)
        assert re.search(r"sample-a\.wasm[^\n]*\bcore\b", answer, re.I)
        evidence = [core, component]
        observation = "Recovered one core import and export, and the component's top-level WIT interface export."

    def read_record(event):
        return {key: event[key] for key in ("id", "command", "exit_code")} | {
            "first_output_line": output(event).splitlines()[0],
            "output_sha256": sha256(output(event).encode()).hexdigest(),
        }

    return {"schema_version": 1, "status": "pass", "exit": result, "thread_id": thread,
            "cli": subprocess.check_output(["codex", "--version"], text=True).strip(),
            "model": model, "model_source": "explicit --model argument",
            "prompt": cases[case],
            "command": ["codex", "exec", "--ephemeral", "--json", "--skip-git-repo-check", "--sandbox",
                        "workspace-write", "--model", model, "-C", str(project), cases[case]],
            "visible_candidates_receipt": "discoverable-skills.json",
            "transcript_sha256": sha256(trace.read_bytes()).hexdigest(),
            "skill_opened": read_record(skill), "guides_reached": [read_record(event) for event in guides],
            "observed_result": observation, "evidence_events": evidence, "answer": texts[-1]["text"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scratch", type=Path)
    parser.add_argument("--model", required=True)
    parser.add_argument("--receipts", type=Path, default=QA / "receipts")
    args = parser.parse_args()
    zone = args.receipts
    inventory = json.loads((zone / "discoverable-skills.json").read_text())
    staging = json.loads((zone / "staged-inputs.json").read_text())
    cases = json.loads((QA / "case.json").read_text())
    for case in ("positive", "nearby"):
        result = check(args.scratch.resolve(), case, inventory, cases, staging, args.model)
        (zone / f"discovery-{case}.json").write_text(json.dumps(result, indent=2) + "\n")
        print(f"PASS {case}: {result['thread_id']}")


if __name__ == "__main__":
    main()
