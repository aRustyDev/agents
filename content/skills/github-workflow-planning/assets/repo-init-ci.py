#!/usr/bin/env python3
"""Select CI lanes and verify same-attempt workflow evidence."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys


def fail(message):
    raise ValueError(message)


def read_json(path, *, object_pairs_hook=None):
    with open(path, encoding="utf-8") as source:
        return json.load(source, object_pairs_hook=object_pairs_hook)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            fail(f"Duplicate JSON key in lane declaration: {key}")
        result[key] = value
    return result


def lanes_from(path):
    declaration = read_json(path, object_pairs_hook=unique_object)
    lanes = declaration.get("lanes")
    if declaration.get("version") != 1 or not isinstance(lanes, list) or not lanes:
        fail("Invalid lane declaration")
    ids, jobs = set(), set()
    for lane in lanes:
        if not isinstance(lane, dict):
            fail("Invalid lane")
        for key in ("id", "job", "workflow", "check"):
            if not isinstance(lane.get(key), str) or not lane[key]:
                fail(f"Lane missing {key}")
        for key in ("events", "paths", "cells"):
            if not isinstance(lane.get(key), list) or not all(isinstance(v, str) and v for v in lane[key]):
                fail(f"Invalid {key} for {lane['id']}")
        if (not lane["events"] or len(set(lane["events"])) != len(lane["events"])
                or not lane["paths"] or not lane["cells"] or len(set(lane["cells"])) != len(lane["cells"])):
            fail(f"Invalid events, paths, or cells for {lane['id']}")
        if lane["id"] in ids or lane["job"] in jobs or lane["job"] == "selector":
            fail("Duplicate lane ID or job")
        ids.add(lane["id"])
        jobs.add(lane["job"])
    return lanes


def git(*args):
    return subprocess.check_output(["git", "--no-replace-objects", *args], stderr=subprocess.DEVNULL)


def valid_sha(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{40}", value) is not None and value != "0" * 40


def verify_checkout_event(event_name, event, tested_sha):
    if not valid_sha(tested_sha):
        fail("Invalid tested checkout SHA")
    try:
        checked_out = git("rev-parse", "--verify", "HEAD").decode("ascii").strip()
    except (subprocess.CalledProcessError, OSError, UnicodeError):
        fail("Cannot verify checked-out HEAD")
    if checked_out != tested_sha:
        fail("Checked-out HEAD does not match tested SHA")

    if event_name == "pull_request":
        message = ("PR checkout does not match the event base and head. Wait for GitHub's merge ref to refresh, "
                   "then trigger a fresh PR event; rerunning this stale event may reuse its SHA.")
        try:
            base = event["pull_request"]["base"]["sha"]
            head = event["pull_request"]["head"]["sha"]
            if not valid_sha(base) or not valid_sha(head):
                fail(message)
            # Read the immutable commit object rather than resolving the mutable
            # PR merge ref, which may advance after this run was scheduled.
            raw = git("cat-file", "commit", tested_sha)
            headers = raw.split(b"\n\n", 1)[0].splitlines()
            parents = [line[7:].decode("ascii") for line in headers if line.startswith(b"parent ")]
            if parents != [base, head]:
                fail(message)
        except (KeyError, TypeError, subprocess.CalledProcessError, OSError, UnicodeError):
            fail(message)
    elif event_name == "push":
        if not isinstance(event, dict) or not valid_sha(event.get("after")) or event["after"] != tested_sha:
            fail("Push event after SHA does not match the tested checkout")
    elif event_name == "merge_group":
        group = event.get("merge_group") if isinstance(event, dict) else None
        if not isinstance(group, dict) or not valid_sha(group.get("head_sha")) or group["head_sha"] != tested_sha:
            fail("Merge group head SHA does not match the tested checkout")


def changed_paths(event_name, event):
    if event_name == "pull_request":
        pr = event["pull_request"]
        base, head = pr["base"]["sha"], pr["head"]["sha"]
    elif event_name == "push":
        base, head = event["before"], event["after"]
    else:
        return None, None, None
    try:
        # A shallow history can yield a plausible merge base while hiding another
        # common ancestor. Do not use it to exclude lanes, even when diff succeeds.
        if git("rev-parse", "--is-shallow-repository").strip() != b"false":
            return base, head, None
        if event_name == "pull_request":
            merge_bases = git("merge-base", "--all", base, head).decode().splitlines()
            # Criss-cross histories can have multiple equally good merge bases.
            # One arbitrary comparison cannot establish complete path coverage.
            if len(merge_bases) != 1:
                return base, head, None
            compare_base = merge_bases[0]
        else:
            compare_base = base
        # Disabling rename detection reports both old and new paths as delete/add.
        # Force submodule changes to be visible regardless of local Git settings.
        changed = git("diff", "--no-renames", "--no-ext-diff", "--ignore-submodules=none",
                      "--raw", "-z", compare_base, head, "--")
        if not changed:
            return base, head, []
        if not changed.endswith(b"\0"):
            return base, head, None
        fields = changed[:-1].split(b"\0")
        if len(fields) % 2:
            return base, head, None
        paths = []
        for header, path in zip(fields[::2], fields[1::2]):
            parts = header.split()
            if (len(parts) != 5 or not re.fullmatch(b":[0-7]{6}", parts[0])
                    or not re.fullmatch(b"[0-7]{6}", parts[1])
                    or not all(re.fullmatch(b"[0-9a-f]{4,64}", obj) for obj in parts[2:4])
                    or not re.fullmatch(b"[A-Z][0-9]*", parts[4]) or not path):
                return base, head, None
            # A gitlink identifies only a nested repository commit, not its
            # changed paths. A parent-repository diff cannot justify exclusions.
            if parts[0] == b":160000" or parts[1] == b"160000":
                return base, head, None
            paths.append(os.fsdecode(path))
        return base, head, paths
    except (subprocess.CalledProcessError, OSError, UnicodeError):
        # Retain the event's selection commits even when their diff is unavailable.
        return base, head, None


MAX_GLOB_VARIANTS = 256
MAX_GLOB_PATTERN_LENGTH = 1024
MAX_GLOB_WORK = 250_000
MAX_SELECTION_WORK = 2_000_000


class PathPatternUncertain(Exception):
    """A pattern cannot be evaluated safely enough to exclude a lane."""


def spend_selection_budget(budget, amount):
    budget[0] -= amount
    if budget[0] < 0:
        raise PathPatternUncertain("path pattern evaluation limit")


def pattern_tokens(pattern, selection_budget):
    """Parse the documented, deliberately restricted GitHub path-glob syntax."""
    if len(pattern) > MAX_GLOB_PATTERN_LENGTH:
        raise PathPatternUncertain("path pattern evaluation limit")
    spend_selection_budget(selection_budget, len(pattern))
    if pattern.startswith("!"):
        raise PathPatternUncertain("unsupported path pattern")
    tokens = []
    offset = 0
    while offset < len(pattern):
        char = pattern[offset]
        if char == "\\":
            offset += 1
            if offset == len(pattern) or pattern[offset] not in "\\*?+[]!{}()@|":
                raise PathPatternUncertain("unsupported path pattern")
            tokens.append(("literal", pattern[offset], "one"))
        elif char == "*":
            if pattern[offset:offset + 3] == "***":
                raise PathPatternUncertain("unsupported path pattern")
            if pattern[offset:offset + 2] == "**":
                tokens.append(("globstar", None, "one"))
                offset += 1
            else:
                tokens.append(("star", None, "one"))
        elif char in "?+":
            if not tokens or tokens[-1][0] not in ("literal", "class") or tokens[-1][2] != "one" or tokens[-1][1] == "/":
                raise PathPatternUncertain("unsupported path pattern")
            kind, value, _ = tokens[-1]
            tokens[-1] = (kind, value, "optional" if char == "?" else "plus")
        elif char == "[":
            end = pattern.find("]", offset + 1)
            if end < 0:
                raise PathPatternUncertain("unsupported path pattern")
            body = pattern[offset + 1:end]
            if not body or not re.fullmatch(r"[A-Za-z0-9-]+", body):
                raise PathPatternUncertain("unsupported path pattern")
            allowed = set()
            index = 0
            while index < len(body):
                first = body[index]
                if first == "-":
                    raise PathPatternUncertain("unsupported path pattern")
                if index + 1 < len(body) and body[index + 1] == "-":
                    if index + 2 >= len(body):
                        raise PathPatternUncertain("unsupported path pattern")
                    last = body[index + 2]
                    if not any(first in group and last in group and first <= last for group in
                               ("0123456789", "ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")):
                        raise PathPatternUncertain("unsupported path pattern")
                    allowed.update(chr(value) for value in range(ord(first), ord(last) + 1))
                    index += 3
                else:
                    allowed.add(first)
                    index += 1
            tokens.append(("class", frozenset(allowed), "one"))
            offset = end
        elif char in "]{}()|":
            raise PathPatternUncertain("unsupported path pattern")
        else:
            tokens.append(("literal", char, "one"))
        offset += 1
    return tokens


def match_tokens(path, tokens, budget, selection_budget):
    """Evaluate a glob without backtracking; stop conservatively at the work bound."""
    def spend():
        budget[0] -= 1
        spend_selection_budget(selection_budget, 1)
        if budget[0] < 0:
            raise PathPatternUncertain("path pattern evaluation limit")

    def closure(states):
        pending = list(states)
        while pending:
            index = pending.pop()
            spend()
            if index < len(tokens):
                kind, _, repeat = tokens[index]
                if (kind in ("star", "globstar") or repeat == "optional") and index + 1 not in states:
                    states.add(index + 1)
                    pending.append(index + 1)
        return states

    states = closure({0})
    for char in path:
        following = set()
        for index in states:
            spend()
            if index == len(tokens):
                continue
            kind, value, repeat = tokens[index]
            if kind == "globstar" or (kind == "star" and char != "/"):
                following.add(index)
            elif (kind == "literal" and char == value) or (kind == "class" and char in value):
                following.add(index + 1)
                if repeat == "plus":
                    following.add(index)
        if not following:
            return False
        states = closure(following)
    return len(tokens) in states


def matches(path, pattern, selection_budget=None):
    # Each recursive directory component can match zero directories. Explore
    # each choice independently; removing only the first misses later empty
    # components when an earlier one matches a nonempty directory.
    pending, seen = [pattern], set()
    budget = [MAX_GLOB_WORK]
    if selection_budget is None:
        selection_budget = [MAX_SELECTION_WORK]

    def enqueue(candidate):
        if candidate not in seen:
            if len(seen) + len(pending) >= MAX_GLOB_VARIANTS:
                raise PathPatternUncertain("path pattern expansion limit")
            pending.append(candidate)

    while pending:
        candidate = pending.pop()
        if candidate in seen:
            continue
        if len(seen) >= MAX_GLOB_VARIANTS:
            raise PathPatternUncertain("path pattern expansion limit")
        seen.add(candidate)
        if match_tokens(path, pattern_tokens(candidate, selection_budget), budget, selection_budget):
            return True
        if candidate.startswith("**/"):
            enqueue(candidate[3:])
        # Lookahead includes overlapping components such as /**/**/.
        spend_selection_budget(selection_budget, len(candidate))
        for match in re.finditer(r"(?=/\*\*/)", candidate):
            offset = match.start()
            spend_selection_budget(selection_budget, len(candidate))
            enqueue(candidate[:offset] + "/" + candidate[offset + 4:])
    return False


def identity(args):
    return {"tested_sha": args.tested_sha, "run_id": str(args.run_id), "attempt": str(args.attempt)}


def select(args):
    # A failed revalidation must not leave an earlier plan available to the gate.
    Path(args.output).unlink(missing_ok=True)
    lanes = lanes_from(args.lanes)
    event = read_json(args.event)
    verify_checkout_event(args.event_name, event, args.tested_sha)
    try:
        base, head, paths = changed_paths(args.event_name, event)
        reason = "full diff unavailable" if paths is None else "complete diff"
    except (KeyError, subprocess.CalledProcessError, OSError, UnicodeError):
        base = head = None
        paths = None
        reason = "full diff unavailable"
    decisions = []
    try:
        # Validate every applicable pattern before matching; an earlier match
        # must not hide a later negation or other unsupported construct.
        selection_budget = [MAX_SELECTION_WORK]
        for lane in lanes:
            if args.event_name in lane["events"]:
                for pattern in lane["paths"]:
                    pattern_tokens(pattern, selection_budget)
        for lane in lanes:
            applicable = args.event_name in lane["events"]
            selected = applicable and (paths is None or any(matches(path, pattern, selection_budget) for path in paths for pattern in lane["paths"]))
            decisions.append({"id": lane["id"], "decision": "expected" if selected else "excluded", "reason": reason if selected or applicable else "event not applicable", "cells": lane["cells"] if selected else []})
    except PathPatternUncertain as error:
        # No lane exclusions are justified when a path pattern could not be
        # evaluated within the bound. Keep non-applicable events excluded.
        decisions = [{"id": lane["id"], "decision": "expected" if args.event_name in lane["events"] else "excluded",
                      "reason": str(error) if args.event_name in lane["events"] else "event not applicable",
                      "cells": lane["cells"] if args.event_name in lane["events"] else []} for lane in lanes]
    plan = {"version": 1, **identity(args), "base": base, "head": head, "decisions": decisions}
    Path(args.output).write_text(json.dumps(plan, separators=(",", ":")) + "\n", encoding="utf-8")


def verify_identity(record, expected):
    if any(record.get(key) != value for key, value in expected.items()):
        fail("Evidence is missing or from another SHA, run, or attempt. Re-run all jobs.")


def check_wiring(args):
    lanes = lanes_from(args.lanes)
    default_branch = args.default_branch
    if (not default_branch or default_branch.startswith("-")
            or subprocess.run(["git", "check-ref-format", "refs/heads/" + default_branch],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode != 0):
        fail("Invalid or unsupported default branch")
    ruby = "require 'yaml'; require 'json'; puts JSON.generate(YAML.safe_load(File.read(ARGV[0])))"
    try:
        workflow = json.loads(subprocess.check_output(["ruby", "-e", ruby, args.workflow], stderr=subprocess.PIPE))
    except (subprocess.CalledProcessError, FileNotFoundError) as error:
        fail(f"Cannot parse caller workflow with Ruby: {error}")
    # Ruby's YAML parser treats the unquoted GitHub key `on` as boolean true;
    # JSON converts that map key to the string "true".
    triggers = workflow.get("on", workflow.get("true"))
    if isinstance(triggers, str):
        events = {triggers}
    elif isinstance(triggers, (list, dict)) and all(isinstance(event, str) and event for event in triggers):
        events = set(triggers)
    else:
        fail("Caller has invalid workflow events")
    if not events:
        fail("Caller has no workflow events")
    required_events = {"pull_request", "push", "workflow_dispatch"}
    missing_events = sorted(required_events - events)
    if missing_events:
        fail(f"Caller is missing required workflow events: {', '.join(missing_events)}")
    # A workflow-level PR path filter can prevent the caller and gate from
    # reporting at all. Path selection belongs in the lane selector instead.
    if not isinstance(triggers, dict):
        fail("Caller pull_request types must include opened, synchronize, reopened, and edited")
    pr = triggers["pull_request"]
    if pr is not None and not isinstance(pr, dict):
        fail("Caller has invalid pull_request configuration")
    if isinstance(pr, dict) and ("paths" in pr or "paths-ignore" in pr):
        fail("Caller pull_request must not use workflow-level path filters")
    types = pr.get("types") if isinstance(pr, dict) else None
    if (not isinstance(types, list) or not all(isinstance(value, str) for value in types)
            or not {"opened", "synchronize", "reopened", "edited"}.issubset(types)):
        fail("Caller pull_request types must include opened, synchronize, reopened, and edited")
    if isinstance(triggers, dict):
        for event in ("push", "pull_request"):
            config = triggers[event]
            if config is None:
                continue
            if not isinstance(config, dict):
                fail(f"Caller has invalid {event} configuration")
            if event == "push" and ("paths" in config or "paths-ignore" in config):
                fail("Caller push must not use workflow-level path filters")
            # Do not guess GitHub's ordered glob/negation semantics. Unfiltered
            # branches or a literal included default branch are provable here.
            if "branches-ignore" in config:
                fail(f"Cannot prove {event} covers the default branch with branches-ignore")
            if "branches" in config:
                branches = config["branches"]
                if (re.search(r"[!+*?\[\]\\]", default_branch)
                        or not isinstance(branches, list) or not all(isinstance(value, str) and value for value in branches)
                        or any(value.startswith("!") for value in branches) or default_branch not in branches):
                    fail(f"Cannot prove {event} covers the default branch")
            elif event == "push" and ("tags" in config or "tags-ignore" in config):
                fail("Caller push tag filters do not include default-branch pushes")
    for lane in lanes:
        if not set(lane["events"]).issubset(events):
            fail(f"Lane {lane['id']} declares events absent from the caller")
    jobs = workflow.get("jobs", {})
    if "selector" not in jobs or jobs.get("gate", {}).get("if") not in ("always()", "${{ always() }}"):
        fail("Caller needs a selector and an always-running gate")
    needs = jobs.get("gate", {}).get("needs", [])
    if isinstance(needs, str):
        needs = [needs]
    expected = {"selector", *(lane["job"] for lane in lanes)}
    if not isinstance(needs, list) or set(needs) != expected or len(needs) != len(expected):
        fail("Gate needs must contain the selector and every declared lane job")
    for lane in lanes:
        job = jobs.get(lane["job"], {})
        if job.get("uses") != "./" + lane["workflow"]:
            fail(f"Caller workflow does not match lane {lane['id']}")
        dependencies = job.get("needs", [])
        if isinstance(dependencies, str):
            dependencies = [dependencies]
        if "selector" not in dependencies:
            fail(f"Lane {lane['id']} must depend on selector")


def index(args):
    lanes = lanes_from(args.lanes)
    begin = "<!-- BEGIN repo-init workflow index -->"
    end = "<!-- END repo-init workflow index -->"
    lines = [begin, "| Lane | Reusable workflow / caller job | Check | Events | Paths | Cells | Command and cwd | Permissions | Inputs and artifacts | Concurrency | Prerequisites | Gate |", "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    def clean(value):
        return value.replace("|", "\\|").replace("\n", " ")
    for lane in lanes:
        columns = [lane["id"], lane["workflow"] + " / " + lane["job"], lane["check"], ", ".join(lane["events"]), ", ".join(lane["paths"]), ", ".join(lane["cells"]), lane.get("command", "pending") + " / " + lane.get("cwd", "."), lane.get("permissions", "pending"), lane.get("handoffs", "pending"), lane.get("concurrency", "pending"), lane.get("prerequisites", "pending"), "yes"]
        lines.append("| " + " | ".join(clean(value) for value in columns) + " |")
    lines.append(end)
    block = "\n".join(lines)
    output = Path(args.output)
    if output.exists():
        # Do not rewrite an unowned document or normalize its line endings.
        with output.open(encoding="utf-8", newline="") as source:
            original = source.read()
        if original.count(begin) != 1 or original.count(end) != 1:
            fail("Existing index must have one pair of repo-init markers; resolve ownership before editing")
        start = re.search(r"(?m)^" + re.escape(begin) + r"(?=\r?$)", original)
        finish = re.search(r"(?m)^" + re.escape(end) + r"(?=\r?$)", original)
        if not start or not finish or start.end() >= finish.start():
            fail("Malformed repo-init index markers; resolve ownership before editing")
        if "\r\n" in original[start.start():finish.end()]:
            block = block.replace("\n", "\r\n")
        rendered = original[:start.start()] + block + original[finish.end():]
    else:
        rendered = "# Workflow index\n\n" + block + "\n"
    with output.open("w", encoding="utf-8", newline="") as destination:
        destination.write(rendered)


def matrix_verdict(args):
    # A failed revalidation must not leave an earlier passing verdict behind.
    Path(args.output).unlink(missing_ok=True)
    cells = json.loads(args.cells)
    if not isinstance(cells, list) or not cells or len(set(cells)) != len(cells) or not all(isinstance(x, str) and x for x in cells):
        fail("Invalid expected cells")
    records = []
    for path in Path(args.records).rglob("*.json"):
        record = read_json(path)
        verify_identity(record, identity(args))
        if record.get("lane") != args.lane or record.get("result") != "success":
            fail("Invalid cell evidence")
        records.append(record.get("cell"))
    if len(records) != len(cells) or set(records) != set(cells):
        missing = sorted(set(cells) - set(records))
        unexpected = sorted(set(records) - set(cells), key=str)
        duplicate = sorted({cell for cell in records if records.count(cell) > 1}, key=str)
        fail(f"Invalid cell evidence for {args.lane}: missing={missing}, duplicate={duplicate}, "
             f"unexpected={unexpected}. Re-run all jobs.")
    result = {"lane": args.lane, **identity(args), "cells": cells, "result": "success"}
    Path(args.output).write_text(json.dumps(result, separators=(",", ":")) + "\n", encoding="utf-8")


def gate(args):
    lanes = lanes_from(args.lanes)
    plan = read_json(args.plan)
    needs = read_json(args.needs)
    verify_identity(plan, identity(args))
    if plan.get("version") != 1 or needs.get("selector", {}).get("result") != "success":
        fail("Selector failed or plan is invalid")
    selector_plan = needs["selector"].get("outputs", {}).get("plan")
    if not selector_plan or json.loads(selector_plan) != plan:
        fail("Selector output does not match plan. Re-run all jobs.")
    decisions = plan.get("decisions")
    if not isinstance(decisions, list) or len(decisions) != len(lanes):
        fail("Missing or duplicate lane decisions")
    indexed = {d.get("id"): d for d in decisions if isinstance(d, dict)}
    if len(indexed) != len(lanes) or set(indexed) != {lane["id"] for lane in lanes}:
        fail("Unknown, missing, or duplicate lane decisions")
    for lane in lanes:
        decision = indexed[lane["id"]]
        if not isinstance(decision.get("reason"), str) or not decision["reason"]:
            fail("Lane decision lacks reason")
        result = needs.get(lane["job"], {})
        if decision.get("decision") == "excluded" and decision.get("cells") == []:
            if result.get("result") != "skipped":
                fail(f"Excluded lane {lane['id']} was not skipped")
            continue
        if decision.get("decision") != "expected" or decision.get("cells") != lane["cells"]:
            fail(f"Invalid decision for {lane['id']}")
        if result.get("result") != "success":
            fail(f"Expected lane {lane['id']} did not succeed")
        verdict = json.loads(result.get("outputs", {}).get("verdict") or "{}")
        verify_identity(verdict, identity(args))
        if verdict.get("lane") != lane["id"] or verdict.get("result") != "success":
            fail(f"Invalid verdict for {lane['id']}")
        if verdict.get("cells") != decision["cells"]:
            fail(f"Verdict cells do not match the planned cells for {lane['id']}. Re-run all jobs.")
    print("All expected lanes passed.")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("select", "gate", "matrix-verdict"):
        command = sub.add_parser(name)
        command.add_argument("--tested-sha", required=True)
        command.add_argument("--run-id", required=True)
        command.add_argument("--attempt", required=True)
        if name in ("select", "gate"):
            command.add_argument("--lanes", required=True)
        if name == "select":
            command.add_argument("--event", required=True)
            command.add_argument("--event-name", required=True)
            command.add_argument("--output", required=True)
        elif name == "gate":
            command.add_argument("--plan", required=True)
            command.add_argument("--needs", required=True)
        else:
            command.add_argument("--lane", required=True)
            command.add_argument("--cells", required=True)
            command.add_argument("--records", required=True)
            command.add_argument("--output", required=True)
    wiring = sub.add_parser("check-wiring")
    wiring.add_argument("--lanes", required=True)
    wiring.add_argument("--workflow", required=True)
    wiring.add_argument("--default-branch", required=True)
    index_parser = sub.add_parser("index")
    index_parser.add_argument("--lanes", required=True)
    index_parser.add_argument("--output", required=True)
    args = parser.parse_args()
    try:
        {"select": select, "gate": gate, "matrix-verdict": matrix_verdict, "check-wiring": check_wiring, "index": index}[args.command](args)
    except (ValueError, TypeError, KeyError, OSError, json.JSONDecodeError) as error:
        print(f"CI evidence error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
