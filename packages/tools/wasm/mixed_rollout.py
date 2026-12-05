"""Exercise two Rust versions on one staging D1 and compare one compatibility flag."""

import argparse
import base64
import json
import os
import subprocess
import tempfile
import time
from contextlib import ExitStack
from hashlib import sha256
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from first_request import staging_api
from hosted_rollback import active, tail_entries, validate_target
from signed_worker import active_versions, save_journal
from layout import example, receipt
from sources import ROOT, read_json, write_json
from staging_rollback import BASE, EXPAND, now, sql
from worker_scenarios import require, versions, wrangler

from examples import worker

HIST = receipt("wasm-deploy", "worker-p0/hosted-staging-rollback.json")
FIXTURE = example("worker-release/staging/mixed-probe.cjs")
FLAG = "legacy_module_registry"
SCHEMA = [("key", "TEXT", 1, 0), ("value", "TEXT", 0, 1), ("writer", "TEXT", 0, 0)]


def schema_gate(info):
    actual = [(c["name"], c["type"], c["pk"], c["notnull"]) for c in info]
    require(
        actual == SCHEMA and all(c["dflt_value"] is None for c in info),
        "incompatible records schema: stop before rollout",
    )


def local_control(binary, env):
    with tempfile.TemporaryDirectory() as directory:
        cfg = Path(directory) / "wrangler.json"
        write_json(
            cfg,
            {
                "name": "mixed-local",
                "compatibility_date": "2026-12-01",
                "d1_databases": [
                    {
                        "binding": "DB",
                        "database_name": "mixed-local",
                        "database_id": "00000000-0000-4000-8000-000000000001",
                    }
                ],
            },
        )

        def execute(statement):
            return sql(binary, cfg, ["--local", "--persist-to", str(cfg.parent / "state")], statement, env)

        for migration in (BASE, EXPAND):
            execute(migration.read_text())
        before = execute("PRAGMA table_info(records)")
        schema_gate(before)
        execute("INSERT INTO records(key,value) VALUES ('control','kept')")
        execute("ALTER TABLE records RENAME COLUMN value TO incompatible_value")
        after = execute("PRAGMA table_info(records)")
        try:
            schema_gate(after)
        except RuntimeError as error:
            stop = str(error)
        else:
            raise RuntimeError("incompatible schema passed the rollout gate")
        execute("ALTER TABLE records RENAME COLUMN incompatible_value TO value")
        schema_gate(execute("PRAGMA table_info(records)"))
        row = execute("SELECT key,value,writer FROM records")
        require(row == [{"key": "control", "value": "kept", "writer": None}], "local recovery lost the row")
        return {
            "host": "disposable local Wrangler D1",
            "at": now(),
            "toolchain": versions(binary, cfg.parent, env),
            "before": before,
            "incompatible": after,
            "stop": stop,
            "recovered": row,
        }


def version_snapshot(src):
    modules = {}
    for m in src["modules"]:
        data = base64.b64decode(m["content_base64"], validate=True)
        require(m["name"] not in modules, "duplicate module")
        modules[m["name"]] = {
            "type": m["content_type"],
            "sha256": sha256(data).hexdigest(),
            "bytes": len(data),
        }
    return {
        "version": src["id"],
        "main_module": src["main_module"],
        "modules": modules,
        "bindings": sorted(src["bindings"], key=lambda b: b["name"]),
        "compatibility_date": src["compatibility_date"],
        "compatibility_flags": src.get("compatibility_flags", []),
        "usage_model": src.get("usage_model"),
        "limits": src.get("limits"),
        "placement": src.get("placement"),
        "urls": src.get("urls", []),
    }


def check_releases(snaps, h):
    local = read_json(receipt("wasm-deploy", "worker-p0/staging-rollback-local.json"))
    for label in ("A", "B"):
        s = snaps[label]
        hashes = {name.removeprefix("./"): module["sha256"] for name, module in s["modules"].items()}
        require(hashes == local["dry_run_payloads"][label], "hosted bytes differ from the local Rust build")
        bindings = {b["name"]: b for b in s["bindings"]}
        require(
            set(bindings) == {"DB", "REHEARSAL_RELEASE", "REHEARSAL_WASM_SHA256"}
            and bindings["DB"].get("id", bindings["DB"].get("database_id")) == h["target"]["database_id"]
            and bindings["REHEARSAL_RELEASE"]["text"] == label
            and bindings["REHEARSAL_WASM_SHA256"]["text"] == h["inputs"][label]["index_bg.wasm"]
            and not s["compatibility_flags"]
            and s["compatibility_date"] == h["compatibility_date"]
            and s["main_module"] == "index.js"
            and len(s["modules"]) == 2
            and [m["sha256"] for m in s["modules"].values() if m["type"] == "application/wasm"]
            == [h["inputs"][label]["index_bg.wasm"]],
            "hosted Rust fixture or D1 binding drift",
        )


def check_variant(a, c):
    require(
        a["version"] != c["version"]
        and not a["compatibility_flags"]
        and c["compatibility_flags"] == [FLAG]
        and {k: v for k, v in a.items() if k not in ("version", "compatibility_flags")}
        == {k: v for k, v in c.items() if k not in ("version", "compatibility_flags")},
        "compatibility comparison changed additional package bytes, bindings or settings",
    )


def paired_rows(keys):
    return [
        {"key": keys[l], "value": "written-" + keys[l], "writer": None if l == "A" else "B"}
        for l in ("A", "B")
    ]


def trial(phase, label, path, expected, *, method="GET", body=None, status=200, override=False):
    return {
        "trial": uuid4().hex[:20],
        "phase": phase,
        "label": label,
        "path": path,
        "method": method,
        "body": body,
        "expected": expected,
        "status_expected": status,
        "targeted": override,
    }


def check_observation(row, ids):
    t = row["trace"]
    require(
        row["status"] == row["status_expected"] and row["response"] == row["expected"], "Worker oracle failed"
    )
    require(
        t["trial"] == row["trial"]
        and t["version"] == ids[row["label"]]
        and t["path"] == row["path"]
        and t["method"] == row["method"]
        and t["outcome"] == "ok",
        "trace disagrees with intended request or version",
    )


def trace_events(files, wanted):
    result = {}
    for f in files:
        for event in tail_entries(f.read_text()):
            req = (event.get("event") or {}).get("request", {})
            url = urlsplit(req.get("url", ""))
            trial_ids = parse_qs(url.query).get("mixed_trial", [])
            if len(trial_ids) != 1 or trial_ids[0] not in wanted:
                continue
            rid = trial_ids[0]
            sample = {
                "trial": rid,
                "version": event.get("scriptVersion", {}).get("id"),
                "path": url.path,
                "method": req.get("method"),
                "outcome": event.get("outcome"),
                "at_ms": event.get("eventTimestamp"),
            }
            require(rid not in result or result[rid] == sample, "ambiguous Worker trace")
            result[rid] = sample
    return result


def send_batch(binary, cfg, name, env, files, ids, rows, timeout=30):
    payload = [{**r, "override": ids[r["label"]] if r["targeted"] else None} for r in rows]
    res = subprocess.run(
        ["node", str(FIXTURE), str(Path(binary).parent.parent / "wrangler"), str(cfg), name],
        check=False,
        cwd=cfg.parent,
        env=env,
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=100,
    )
    require(res.returncode == 0, "private binding batch failed: " + res.stderr[-400:])
    responses = [
        json.loads(line.removeprefix("MIXED_RESULT "))
        for line in res.stdout.splitlines()
        if line.startswith("MIXED_RESULT ")
    ]
    require(
        [v["trial"] for v in responses] == [r["trial"] for r in rows], "missing or reordered binding response"
    )
    wanted = {r["trial"] for r in rows}
    deadline = time.monotonic() + timeout
    while True:
        events = trace_events(files, wanted)
        if set(events) == wanted:
            break
        require(
            time.monotonic() < deadline, "missing version trace for " + str(sorted(wanted - events.keys()))
        )
        time.sleep(0.5)
    for row, v in zip(rows, responses, strict=True):
        row.update(status=v["status"], response=v["body"], trace=events[row["trial"]])
    return rows


def split(state):
    return {v["version_id"]: v["percentage"] for v in state["versions"]}


class Traffic:
    def __init__(self, api, target, base, rec, save):
        self.api, self.target, self.base, self.rec, self.save = api, target, base, rec, save

    def current(self):
        return active_versions(self.api, self.target)

    def switch(self, desired, purpose):
        current = self.current()
        expected = self.rec["changes"][-1]["state"] if self.rec["changes"] else self.rec["baseline"]
        require(current == expected, "deployment changed independently; inspect it before moving traffic")
        self.rec["pending"] = {"from": current, "to": desired, "purpose": purpose}
        self.save()
        resp = self.api(
            "POST",
            self.base + "/deployments",
            {
                "strategy": "percentage",
                "versions": [{"version_id": k, "percentage": v} for k, v in desired.items()],
                "annotations": {"workers/message": self.rec["run_id"] + " " + purpose},
            },
        )
        state = self.current()
        require(
            state["deployment_id"] == resp["id"] and split(state) == desired, "deployment readback differs"
        )
        self.rec["changes"].append({"purpose": purpose, "state": state, "at": now()})
        self.rec.pop("pending")
        self.save()

    def restore(self):
        current = self.current()
        pending = self.rec.get("pending")
        if pending and current != pending["from"]:
            history = self.api("GET", self.base + "/deployments")["deployments"]
            match = next((d for d in history if d["id"] == current["deployment_id"]), {})
            require(
                split(current) == pending["to"]
                and (match.get("annotations") or {}).get("workers/message")
                == self.rec["run_id"] + " " + pending["purpose"],
                "ambiguous deployment ownership; inspect staging",
            )
            self.rec["changes"].append({"purpose": pending["purpose"], "state": current, "at": now()})
        self.rec.pop("pending", None)
        self.save()
        expected = self.rec["changes"][-1]["state"] if self.rec["changes"] else self.rec["baseline"]
        require(expected == current, "deployment changed independently; leave it for operator review")
        baseline = {self.rec["versions"]["A"]: 100}
        if split(current) != baseline:
            self.switch(baseline, "restore A")
        require(split(self.current()) == baseline, "final traffic differs")


def validated_target(target, approved, history):
    validate_target(target, approved)
    require(
        target == history["target"] and target["probe_transport"] == "remote-service-binding",
        "target differs from the dedicated Rust/D1 rehearsal",
    )


def endpoints(target):
    account = "/accounts/" + target["account_id"]
    name = target["worker"]
    return (
        account + "/workers/scripts/" + name,
        account + "/workers/workers/" + name + "/versions",
        account + "/d1/database/" + target["database_id"] + "/query",
    )


def db_read(api, db, statement, params=()):
    result = api("POST", db, {"sql": statement, "params": list(params)})
    require(len(result) == 1 and result[0]["success"], "D1 query failed")
    return result[0]["results"]


def observed_rows(api, db, keys):
    return db_read(
        api,
        db,
        "SELECT key,value,writer FROM records WHERE key IN (?,?) ORDER BY key",
        [keys["A"], keys["B"]],
    )


def rollout(target, approved, out, preflight):
    h = read_json(HIST)
    validated_target(target, approved, h)
    ids = dict(h["versions"])
    env = dict(os.environ, CI="1", WRANGLER_SEND_METRICS="false", CLOUDFLARE_ACCOUNT_ID=target["account_id"])
    binary = wrangler("rust-worker-d1", env, False)
    require(
        preflight["toolchain"] == versions(binary, ROOT, env)
        and preflight["stop"] == "incompatible records schema: stop before rollout",
        "disposable schema control missing",
    )
    api = staging_api()
    script, versions_path, db = endpoints(target)
    current = active_versions(api, target)
    require(active(current) == ids["A"], "expected the known Rust A at 100%")
    public = api("GET", script + "/subdomain")
    require(
        public == {"enabled": False, "previews_enabled": False}, "unexpected public endpoint configuration"
    )
    schema = db_read(api, db, "PRAGMA table_info(records)")
    schema_gate(schema)
    key = uuid4().hex[:16]
    keys = {l: "mix-" + key + "-" + l.lower() for l in ("A", "B")}
    require(not observed_rows(api, db, keys), "synthetic row keys already exist")
    reference = h["steps"][-1]["d1_after_rollback"]

    def src(v):
        return api("GET", versions_path + "/" + v + "?include=modules")

    source = src(ids["A"])
    snaps = {"A": version_snapshot(source), "B": version_snapshot(src(ids["B"]))}
    check_releases(snaps, h)
    rec = {
        "scenario": "mixed-rust-d1-rollout",
        "schema": 1,
        "run_id": "mix-" + key,
        "started_at": now(),
        "worker": approved,
        "database_id": target["database_id"],
        "versions": ids,
        "version_readbacks": snaps,
        "baseline": current,
        "public": public,
        "expanded_schema": schema,
        "schema_control": preflight,
        "keys": keys,
        "reference": reference,
        "changes": [],
        "trials": [],
        "completed": False,
        "build_toolchain": h["local_build_toolchain"],
        "hosted_engine_revision": "unreported",
    }
    out.touch(exist_ok=False)

    def save():
        save_journal(out, rec)

    save()
    traffic = Traffic(api, target, script, rec, save)
    # Clone only the documented runtime inputs, preserving the exact bundled module bytes.
    body = {
        "main_module": source["main_module"],
        "compatibility_date": source["compatibility_date"],
        "compatibility_flags": [FLAG],
        "bindings": source["bindings"],
        "modules": source["modules"],
    }
    candidate = api("POST", versions_path, body)
    ids["C"] = candidate["id"]
    save()
    snaps["C"] = version_snapshot(src(ids["C"]))
    check_variant(snaps["A"], snaps["C"])
    save()
    with tempfile.TemporaryDirectory(prefix="mix-", dir="/tmp") as tmp, ExitStack() as stack:
        scratch = Path(tmp)
        cfg = scratch / "probe.json"
        tcfg = scratch / "tail.json"
        write_json(
            cfg,
            {
                "name": approved + "-probe",
                "account_id": target["account_id"],
                "compatibility_date": h["compatibility_date"],
                "services": [{"binding": "STAGING", "service": approved, "remote": True}],
            },
        )
        write_json(
            tcfg,
            {
                "name": approved,
                "account_id": target["account_id"],
                "compatibility_date": h["compatibility_date"],
            },
        )
        files = []
        for n in range(2):
            path = scratch / f"tail-{n}.json"
            files.append(path)
            log = stack.enter_context(path.open("w"))
            err = stack.enter_context((scratch / f"tail-{n}.err").open("w"))
            stack.enter_context(
                worker(
                    [binary, "tail", approved, "--config", str(tcfg), "--format", "json"],
                    scratch,
                    env,
                    log,
                    stderr=err,
                )
            )

        def observe(rows, timeout=30):
            state = traffic.current()
            expected = rec["changes"][-1]["state"] if rec["changes"] else current
            require(state == expected, "unrecognized deployment before request batch")
            observed = send_batch(binary, cfg, approved, env, files, ids, rows, timeout)
            require(traffic.current() == state, "deployment changed during request batch")
            for observation in observed:
                observation["deployment_id"] = state["deployment_id"]
            rec["trials"].extend(observed)
            save()
            for row in observed:
                check_observation(row, ids)

        def identity(label):
            return {
                "release": "B" if label == "B" else "A",
                "wasm_sha256": h["inputs"]["B" if label == "B" else "A"]["index_bg.wasm"],
            }

        def ready(labels, targeted):
            last = None
            for attempt in range(5):
                try:
                    observe(
                        [trial("ready", l, "/version", identity(l), override=targeted) for l in labels],
                        timeout=6,
                    )
                    return
                except RuntimeError as exc:
                    last = exc
                    time.sleep(2)
            raise RuntimeError("serving-version readiness failed") from last

        def oracle(phase, label):
            return [
                trial(phase, label, "/version", identity(label)),
                trial(phase, label, "/records/" + reference["key"], {"value": reference["value"]}),
                trial(
                    phase,
                    label,
                    "/records/" + keys["A"],
                    "invalid record",
                    method="PUT",
                    body={"value": ""},
                    status=400,
                ),
            ]

        def reads(phase, labels, targeted=False):
            return [
                trial(
                    phase,
                    l,
                    "/records/" + keys[writer],
                    {"value": "written-" + keys[writer]},
                    override=targeted,
                )
                for l in labels
                for writer in ("A", "B")
            ]

        try:
            ready(["A"], False)
            traffic.switch({ids["A"]: 50, ids["B"]: 50}, "mixed A/B")
            ready(["A", "B"], True)
            require(split(traffic.current()) == {ids["A"]: 50, ids["B"]: 50}, "split drift before writes")
            observe(
                [
                    trial(
                        "mixed-write",
                        l,
                        "/records/" + keys[l],
                        {"value": "written-" + keys[l]},
                        method="PUT",
                        body={"value": "written-" + keys[l]},
                        override=True,
                    )
                    for l in ("A", "B")
                ]
            )
            observe(reads("mixed-read", ["A", "B"], True))
            rec["mixed_rows"] = observed_rows(api, db, keys)
            require(rec["mixed_rows"] == paired_rows(keys), "mixed D1 writer markers differ")
            traffic.restore()
            ready(["A"], False)
            observe(reads("restored-read", ["A"]))
            rec["restored_rows"] = observed_rows(api, db, keys)
            require(rec["restored_rows"] == paired_rows(keys), "restored A lost writes")
            print(
                "50/50 Rust A/B writes and four reads verified. A restored and both SQL rows retained.",
                flush=True,
            )
            observe(oracle("compat-baseline", "A"))
            traffic.switch({ids["C"]: 100}, "isolated flag")
            ready(["C"], False)
            observe(oracle("compat-candidate", "C"))
        finally:
            traffic.restore()
        ready(["A"], False)
        observe(
            reads("final-read", ["A"])
            + [trial("final-reference", "A", "/records/" + reference["key"], {"value": reference["value"]})]
        )
        rec["final"] = {
            "deployment": traffic.current(),
            "rows": observed_rows(api, db, keys),
            "public": api("GET", script + "/subdomain"),
            "at": now(),
        }
        require(
            rec["final"]["rows"] == paired_rows(keys) and rec["final"]["public"] == public,
            "final row or exposure drift",
        )
        rec["completed"] = True
        verify(rec)
        save()


def verify(rec):
    h = read_json(HIST)
    require(rec["completed"] and rec["scenario"] == "mixed-rust-d1-rollout", "incomplete mixed rehearsal")
    ids = rec["versions"]
    snaps = rec["version_readbacks"]
    keys = rec["keys"]
    require(
        {l: ids[l] for l in ("A", "B")} == h["versions"] and len(set(ids.values())) == 3,
        "wrong original versions",
    )
    for l in ids:
        require(snaps[l]["version"] == ids[l], "readback version mismatch")
    require(
        rec["worker"] == h["target"]["worker"] and rec["database_id"] == h["target"]["database_id"],
        "wrong recorded staging target",
    )
    check_releases(snaps, h)
    check_variant(snaps["A"], snaps["C"])
    schema_gate(rec["expanded_schema"])
    control = rec["schema_control"]
    schema_gate(control["before"])
    try:
        schema_gate(control["incompatible"])
    except RuntimeError as exc:
        require(control["stop"] == str(exc), "wrong schema stop")
    else:
        raise RuntimeError("negative schema control passed")
    require(
        control["recovered"] == [{"key": "control", "value": "kept", "writer": None}],
        "negative-control recovery absent",
    )
    require(keys["A"] != keys["B"] and keys["A"] < keys["B"], "mixed keys must be distinct and ordered")
    both = paired_rows(keys)
    require(
        rec["mixed_rows"] == rec["restored_rows"] == rec["final"]["rows"] == both,
        "D1 row values or writer markers differ",
    )
    traffic = [split(c["state"]) for c in rec["changes"]]
    require(
        traffic == [{ids["A"]: 50, ids["B"]: 50}, {ids["A"]: 100}, {ids["C"]: 100}, {ids["A"]: 100}]
        and rec["final"]["deployment"] == rec["changes"][-1]["state"]
        and active(rec["baseline"]) == ids["A"],
        "wrong deployment history",
    )
    require(
        rec["final"]["public"] == rec["public"] == {"enabled": False, "previews_enabled": False},
        "public endpoint drift",
    )
    rows = [x for x in rec["trials"] if x["phase"] != "ready"]
    require(
        len(rows) == 17 and len({x["trial"] for x in rows}) == len(rows),
        "missing or duplicate data trials",
    )
    deployments = {
        phase: rec["changes"][index]["state"]["deployment_id"]
        for index, phases in enumerate(
            (
                ("mixed-write", "mixed-read"),
                ("restored-read", "compat-baseline"),
                ("compat-candidate",),
                ("final-read", "final-reference"),
            )
        )
        for phase in phases
    }
    for x in rows:
        require(x["deployment_id"] == deployments.get(x["phase"]), "trial belongs to another deployment")
        check_observation(x, ids)
    for phase, labels, verb in (
        ("mixed-write", "AB", "PUT"),
        ("mixed-read", "AB", "GET"),
        ("restored-read", "A", "GET"),
        ("final-read", "A", "GET"),
    ):
        expected = {
            (l, "/records/" + keys[w], "written-" + keys[w])
            for l in labels
            for w in "AB"
            if verb != "PUT" or l == w
        }
        actual = [x for x in rows if x["phase"] == phase]
        require(
            len(actual) == len(expected)
            and all(
                x["method"] == verb
                and x["status"] == 200
                and x["targeted"] == phase.startswith("mixed")
                and (verb != "PUT" or x["body"] == x["response"])
                for x in actual
            )
            and {(x["label"], x["path"], x["response"]["value"]) for x in actual} == expected,
            "incomplete " + phase,
        )
    for p, l in (("compat-baseline", "A"), ("compat-candidate", "C")):
        found = [x for x in rows if x["phase"] == p]
        expected = [
            ("GET", "/version", 200, {"release": "A", "wasm_sha256": h["inputs"]["A"]["index_bg.wasm"]}),
            ("GET", "/records/" + rec["reference"]["key"], 200, {"value": rec["reference"]["value"]}),
            ("PUT", "/records/" + keys["A"], 400, "invalid record"),
        ]
        require(
            [(x["method"], x["path"], x["status"], x["response"]) for x in found] == expected
            and all(x["label"] == l and not x["targeted"] for x in found)
            and found[-1]["body"] == {"value": ""},
            "compatibility oracle mismatch",
        )
    (last,) = [x for x in rows if x["phase"] == "final-reference"]
    require(
        rec["reference"] == h["steps"][-1]["d1_after_rollback"]
        and last["label"] == "A"
        and last["method"] == "GET"
        and last["path"] == "/records/" + rec["reference"]["key"]
        and last["response"] == {"value": rec["reference"]["value"]},
        "old D1 row changed",
    )
    print(
        "Mixed rollout verified: both writers, four reads, restored D1 rows and a one-flag oracle comparison."
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="action", required=True)
    sub.add_parser("preflight").add_argument("output", type=Path)
    for action in ("hosted", "recover"):
        p = sub.add_parser(action)
        p.add_argument("receipt", type=Path)
        p.add_argument("--target", type=Path, required=True)
        p.add_argument("--approve-worker", required=True)
        if action == "hosted":
            p.add_argument("--preflight", type=Path, required=True)
    sub.add_parser("verify").add_argument("receipt", type=Path)
    args = cli.parse_args()
    if args.action == "preflight":
        env = dict(os.environ, CI="1", WRANGLER_SEND_METRICS="false")
        write_json(args.output, local_control(wrangler("rust-worker-d1", env, False), env))
    elif args.action == "verify":
        verify(read_json(args.receipt))
    elif args.action == "hosted":
        rollout(read_json(args.target), args.approve_worker, args.receipt, read_json(args.preflight))
        verify(read_json(args.receipt))
    else:
        target = read_json(args.target)
        h = read_json(HIST)
        validated_target(target, args.approve_worker, h)
        rec = read_json(args.receipt)
        require(
            not rec["completed"]
            and rec["worker"] == target["worker"]
            and rec["database_id"] == target["database_id"]
            and rec["versions"]["A"] == h["versions"]["A"]
            and rec["scenario"] == "mixed-rust-d1-rollout",
            "wrong recovery journal",
        )
        api = staging_api()
        script, _, db = endpoints(target)
        traffic = Traffic(api, target, script, rec, lambda: save_journal(args.receipt, rec))
        traffic.restore()
        rec["recovery"] = {
            "deployment": traffic.current(),
            "rows": observed_rows(api, db, rec["keys"]),
            "at": now(),
        }
        save_journal(args.receipt, rec)
        print("Original deployment restored. D1 readback recorded in the incomplete journal.")


if __name__ == "__main__":
    main()
