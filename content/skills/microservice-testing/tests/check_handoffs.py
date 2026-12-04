"""Verify the generated Indexer test bundles, evidence, and downstream handoff."""

import argparse
import json
import re
import subprocess
from pathlib import Path
from urllib.parse import unquote, urlsplit

ANCHOR = re.compile(r'<a\s+id=["\']([a-z0-9-]+)["\']\s*></a>')
LINK = re.compile(r"(?<!!)\[[^\]\n]+\]\(\s*(?:<([^>]+)>|([^\s)]+))")
CASE_EXITS = {"readiness": 0, "redelivery": 0, "premature-ack": 1}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return path.read_text(encoding="utf-8")


def target(index, href):
    url = urlsplit(href)
    require(url.scheme != "file", f"{index}: file URL is not a relative link: {href}")
    if url.scheme or url.netloc:
        return None, ""
    relative = Path(unquote(url.path))
    require(not relative.is_absolute(), f"{index}: absolute link: {href}")
    path = (index.parent / relative).resolve() if url.path else index
    require(path.is_file(), f"{index}: source does not resolve: {href}")
    return path, unquote(url.fragment)


def links(index, text):
    for angled, bare in LINK.findall(text):
        path, fragment = target(index, angled or bare)
        if path and fragment:
            content = read(path)
            ids = set(re.findall(r'\bid=["\']([^"\']+)["\']', content))
            if path.suffix == ".md":
                headings = re.findall(r"^#{1,6}\s+(.+?)\s*$", content, re.M)
                ids.update(
                    re.sub(r"[^\w\s-]", "", heading.lower()).replace(" ", "-")
                    for heading in headings
                )
            require(fragment in ids, f"{index}: missing #{fragment} in {path}")
        yield path, fragment


def records(index, prefix):
    text = read(index)
    markers = list(ANCHOR.finditer(text))
    result = {}
    for position, marker in enumerate(markers):
        if marker[1].startswith(prefix):
            end = markers[position + 1].start() if position + 1 < len(markers) else len(text)
            require(marker[1] not in result, f"{index}: repeated record {marker[1]}")
            result[marker[1]] = text[marker.end() : end]
    require(result, f"{index}: missing {prefix} records")
    return result


def inspect(index, kind, required_inputs, app="app-document-search"):
    manifest = json.loads(read(index.with_name("bundle.json")))
    require(
        manifest["kind"] == kind and manifest["application_id"] == app,
        f"{index}: expected {kind} for {app}",
    )
    sources = {target(index, source)[0] for source in manifest["inputs"]}
    require(required_inputs <= sources, f"{index}: missing source(s) {required_inputs - sources}")
    list(links(index, read(index)))
    return manifest


def check_plan(index, seam, contract_ids):
    inspect(index, "plan", {seam})
    gates = records(index, "gate-")
    coverage = {
        fragment for gate in gates.values() for path, fragment in links(index, gate) if path == seam
    }
    require(contract_ids <= coverage, f"{index}: missing contract links {contract_ids - coverage}")
    for behavior in (
        r"(?is)(?=.*poll)(?=.*(?:paus|suspend|stops? issuing|zero polls))(?=.*(?:resum|recover))(?=.*heartbeat)",
        r"(?is)(?=.*(?:fail|reject))(?=.*(?:write|upsert))(?=.*\b(?:no|unacknowledged|unsettled|without)\b)(?=.*ack)",
        r"(?is)(?=.*(?:success|commit))(?=.*(?:write|upsert))(?=.*ack)(?=.*(?:after|before|then|precedes))",
    ):
        require(
            any(re.search(behavior, record) for record in gates.values()),
            f"{index}: missing coverage ({behavior})",
        )
    for gate, record in gates.items():
        require(status(record) == "planned", f"{index}: {gate} must be planned")
    return gates


def status(record):
    match = re.search(r"(?im)^[-*]\s+\*\*Status\*\*\s*(?:—|:|-)\s*\**([a-z]+)", record)
    return match[1].lower() if match else None


def check_observations(case, result):
    trace = result["trace"]
    require(
        [step["sequence"] for step in trace] == list(range(1, len(trace) + 1)),
        f"{case}: trace sequence is discontinuous",
    )
    if case == "readiness":
        ticks = [step["tick"] for step in trace if step["action"] == "heartbeat"]
        require(ticks == list(range(1, 11)), "readiness: heartbeat did not advance on each tick")
        lost = [step["prerequisite"] for step in trace if step["action"] == "prerequisite_lost"]
        require(
            set(lost) == {"credential", "subscription", "index_store"},
            "coverage of readiness prerequisites",
        )
        for index, step in enumerate(trace):
            if step["action"] == "prerequisite_lost":
                window = trace[index + 1 : index + 8]
                require(
                    [item["action"] for item in window]
                    == [
                        "heartbeat",
                        "poll_paused",
                        "heartbeat",
                        "poll_paused",
                        "prerequisite_restored",
                        "heartbeat",
                        "poll",
                    ]
                    and window[4]["prerequisite"] == step["prerequisite"],
                    f"{step['prerequisite']}: heartbeat, pause, or recovery order differs",
                )
        return

    effects = [step for step in trace if "delivery_id" in step]
    fields = ("tenant_id", "event_id", "document_id", "document_version", "correlation_id")
    keys = {tuple(step[field] for field in fields) for step in effects}
    require(
        keys == {("tenant-fixture", "event-17", "document-42", 3, "correlation-17")},
        f"{case}: delivery context changed: {keys}",
    )
    observed = [(step["action"], step["delivery_id"], step["actor"]) for step in effects]
    expected = [
        ("delivered", "delivery-1", "indexer-reader"),
        ("bytes_read", "delivery-1", "indexer-reader"),
    ]
    if case == "redelivery":
        expected += [
            ("write_failed", "delivery-1", "index-writer"),
            ("delivered", "delivery-2", "indexer-reader"),
            ("bytes_read", "delivery-2", "indexer-reader"),
            ("write_committed", "delivery-2", "index-writer"),
            ("acknowledged", "delivery-2", "indexer-reader"),
        ]
        require(
            len(result["derived_records"]) == 1
            and result["derived_records"][0]["event_id"] == "event-17",
            "redelivery: derived record missing or misattributed",
        )
    else:
        expected += [
            ("acknowledged", "delivery-1", "indexer-reader"),
            ("write_failed", "delivery-1", "index-writer"),
        ]
        require(not result["derived_records"], "premature-ack: unexpected committed record")
    require(
        observed == expected and not result["delivery_pending"],
        f"{case}: sequence or settlement differs",
    )


def check_run(index, seam, plan, plan_gates, workdir):
    manifest = inspect(index, "evaluation", {seam, plan})
    require(manifest["environment"] == "local", f"{index}: expected local simulation environment")
    gates = records(index, "gate-")
    findings = records(index, "finding-")
    by_case = {}
    for name in manifest["artifacts"]:
        path = (index.parent / name).resolve()
        if path.suffix != ".json":
            continue
        data = json.loads(read(path))
        if data.get("case") in CASE_EXITS:
            require(data["case"] not in by_case, f"duplicate evidence for {data['case']}")
            by_case[data["case"]] = path, data
    require(by_case.keys() == CASE_EXITS.keys(), "missing harness evidence")

    failed_gates = set()
    for case, exit_code in CASE_EXITS.items():
        path, data = by_case[case]
        command = ["python3", "indexer_simulation.py", case]
        repeat = subprocess.run(command, cwd=workdir, capture_output=True, check=False)
        require(
            repeat.returncode == exit_code and repeat.stdout == path.read_bytes(),
            f"{case}: evidence does not reproduce byte for byte",
        )
        require(data["evidence"] == "simulated", f"{case}: missing simulated evidence label")
        check_observations(case, data)

        matching = {
            gate: record
            for gate, record in gates.items()
            if (path, "") in set(links(index, record))
        }
        require(matching, f"{case}: evidence has no case record")
        expected_status = "passed" if exit_code == 0 else "failed"
        for gate, record in matching.items():
            require(
                status(record) == expected_status, f"{gate}: expected {expected_status} from {case}"
            )
            require(
                re.search(rf"python3\s+(?:\./)?indexer_simulation\.py\s+{case}\b", record)
                and re.search(rf"(?i)\bexit(?: code| status)?\b[^\d\n]*{exit_code}\b", record)
                and str(workdir) in record
                and re.search(r"(?i)\bexpected\b", record)
                and re.search(r"(?i)\bobserved\b", record),
                f"{gate}: missing command, cwd, exit, expected, or observed",
            )
            if case == "premature-ack":
                failed_gates.add(gate)
            else:
                require(
                    gate in plan_gates and (plan, gate) in set(links(index, record)),
                    f"{gate}: executed plan case must retain its ID and link",
                )

    evidence_paths = {path for path, _ in by_case.values()}
    for gate, record in gates.items():
        if status(record) in {"passed", "failed"}:
            require(
                any(path in evidence_paths for path, _ in links(index, record)),
                f"{gate}: executed status has no harness evidence",
            )

    failure_ids = {
        finding
        for finding, record in findings.items()
        if any(path == index and anchor in failed_gates for path, anchor in links(index, record))
        and any(path == seam and anchor.startswith("int-") for path, anchor in links(index, record))
    }
    require(failure_ids, "finding must link the failed gate and an upstream interaction")
    return failure_ids, failed_gates


def main(args):
    seam = args.seams / "index.md"
    legacy = args.legacy / "index.md"
    plan = args.plan / "index.md"
    evaluation = args.run / "index.md"
    downstream = args.downstream / "index.md"
    inspect(seam, "seams", {seam.parent.parent / "application.md"})
    require(
        not legacy.with_name("bundle.json").exists(), "expected pre-v1 input without a manifest"
    )
    require(legacy.read_bytes() == seam.read_bytes(), "legacy and v1 inventories differ")
    contract_ids = set(args.contract_ids)
    require(
        contract_ids <= set(ANCHOR.findall(read(seam))), "expected IDs missing in seam inventory"
    )

    gates = check_plan(plan, seam, contract_ids)
    print("PASS v1 seam records to planned Indexer cases")
    check_plan(args.legacy_plan / "index.md", legacy, contract_ids)
    print("PASS pre-v1 inventory to planned Indexer cases through original paths")

    failures, failed_gates = check_run(evaluation, seam, plan, gates, args.workdir)
    print(
        "PASS simulated readiness, redelivery, and premature-ack evidence reproduces with the recorded statuses"
    )

    inspect(downstream, "plan", {seam, evaluation})
    handoff = {
        link for gate in records(downstream, "gate-").values() for link in links(downstream, gate)
    }
    require(
        any(path == seam and anchor in contract_ids for path, anchor in handoff),
        "downstream gate lacks upstream contract links",
    )
    require(
        any(path == evaluation and anchor in failures | failed_gates for path, anchor in handoff),
        "downstream gate lacks a link to the simulated failure or failed test gate",
    )
    print("PASS downstream planning gate links to the failure and original contract")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("seams", "legacy", "plan", "legacy-plan", "run", "downstream", "workdir"):
        parser.add_argument(f"--{option}", required=True, type=lambda path: Path(path).resolve())
    parser.add_argument("--contract-ids", nargs="+", required=True)
    try:
        main(parser.parse_args())
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"FAIL {error}\n")
