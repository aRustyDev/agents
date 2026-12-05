"""Extract actual skill and guide reads from the fresh Codex command traces."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

WORKSPACE = Path(__file__).resolve().parents[3]
ENTRY = re.compile(r"(?P<path>(?:[/~.\w-]+/)?skills/(?:wasm/)?[-:\w]+/SKILL\.md)")
GUIDE = re.compile(r"(?P<path>docs/refs/[\w/-]+\.md|examples/[\w/-]+/README\.md)")
BRACE = re.compile(r"([\w/-]*)\{([\w,-]+)\}([\w./-]*)")
READ = re.compile(r"\b(?:cat|sed|head|tail|nl|awk|rg|grep)\s|\.read_text\(")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def unique(items):
    return list(dict.fromkeys(items))


def entry_name(path):
    entry = Path(path).parent
    if entry.parent.name == "wasm" and not entry.name.startswith("wasm-"):
        return "wasm-" + entry.name
    return entry.name


def guide_evidence(relative, output):
    relative = relative.replace("examples/", "assets/examples/", 1) if relative.startswith("examples/") else relative
    candidates = sorted((WORKSPACE / ".agents/skills").glob(f"wasm-*/{relative}"))
    for path in candidates:
        if not path.is_file():
            continue
        for line in path.read_text().splitlines():
            line = line.strip()
            if len(line) >= 24 and (line.startswith(("#", "title:", "description:")) or len(line) > 65):
                if line in output:
                    return line[:150]
    return None


def inspect(root, identity, job):
    trace = root / f"traces/{identity}.jsonl"
    runfile = trace.with_suffix(".json")
    if not runfile.is_file():
        return {"status": "pending", "prompt": job["prompt"], "expected_lead": job["expected_lead"]}
    run = json.loads(runfile.read_text())
    assert run["transcript_sha256"] == digest(trace)
    events = [json.loads(line) for line in trace.read_text().splitlines()]
    items = [event["item"] for event in events if event["type"] == "item.completed"]
    reads = []
    for item in items:
        if item["type"] != "command_execution":
            continue
        command = item["command"]
        output = item["aggregated_output"]
        paths = BRACE.sub(lambda m: " ".join(m[1] + part + m[3] for part in m[2].split(",")), command)
        if not READ.search(command) or "SKILL.md" not in paths and not GUIDE.search(paths):
            continue
        entries = []
        for match in ENTRY.finditer(paths):
            path = match["path"]
            name = entry_name(path)
            if re.search(rf"^name:\s*{re.escape(name)}\s*$", output, re.M):
                entries.append(path)
        if not entries and "SKILL.md" in command:
            entries = [f"{name}/SKILL.md (dynamic path)" for name in
                       re.findall(r"^name:\s*(wasm-[a-z-]+)\s*$", output, re.M)]
        guides = {guide: guide_evidence(guide, output) for guide in
                  unique(match["path"] for match in GUIDE.finditer(paths))}
        guides = {guide: excerpt for guide, excerpt in guides.items() if excerpt}
        if entries or guides:
            reads.append({"event": item["id"], "command": command, "command_exit": item["exit_code"],
                          "entries": unique(entries), "guides": guides})
    entry_paths = unique(path for read in reads for path in read["entries"])
    entries = unique(entry_name(path) for path in entry_paths)
    guides = unique(guide for read in reads for guide in read["guides"])
    final = next((item["text"] for item in reversed(items) if item["type"] == "agent_message"), None)
    return {
        **run, "prompt": job["prompt"], "expected_lead": job["expected_lead"],
        "thread_id": next((e["thread_id"] for e in events if e["type"] == "thread.started"), None),
        "turn_completed": any(e["type"] == "turn.completed" for e in events),
        "selected_lead": entries[0] if entries else None, "entries": entry_paths,
        "guides": guides, "reads": reads, "final_response": final,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scratch", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    root = args.scratch.resolve()
    jobs = json.loads((root / "jobs.json").read_text())
    report = {identity: inspect(root, identity, job) for identity, job in jobs.items()}
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    for identity, result in report.items():
        if "exit" in result:
            print(identity, result["exit"], result["selected_lead"],
                  ", ".join(result["guides"]), sep="\t")


if __name__ == "__main__":
    main()
