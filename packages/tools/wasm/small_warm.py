"""Measure the 533-byte scanner and matched no-op on the private staging binding."""

import argparse
import base64
import json
import math
import os
import subprocess
import tempfile
import time
from collections import Counter
from contextlib import ExitStack
from functools import partial
from hashlib import sha256
from pathlib import Path
from statistics import median

import first_request as first
import hosted_hot_path as hot
from hosted_rollback import active, staging_client, validate_target
from signed_worker import active_versions, save_journal
from layout import PACKAGE, receipt
from sources import ROOT, read_json, write_json
from worker_scenarios import (
    digest,
    expect_json,
    local_worker,
    require,
    versions,
    wrangler,
)

from examples import request, worker

PLAN = hot.FIXTURE / "small-warm-protocol.json"
PARENT = receipt("wasm-tuning", "worker-p0/hosted-first-request.json")
PROXY = PACKAGE / "private_staging_probe.cjs"
CHECK = hot.FIXTURE / "check-proxy.cjs"
ARMS = ("scan", "skip")
PHASE_NS = ("prepare_ns", "fetch_headers_ns", "drain_ns")
SPAN_NS = (*PHASE_NS, "upstream_ns", "total_ns")


def payload():
    return hot.workloads(read_json(hot.PROTOCOL))["small"]


def schedule(plan, block):
    first_arm = plan["first_arm_by_block"][block]
    other = "skip" if first_arm == "scan" else "scan"
    warm = [
        mode
        for pair in range(plan["pairs_per_block"])
        for mode in ((first_arm, other) if pair % 2 == 0 else (other, first_arm))
    ]
    for i, arm in enumerate([first_arm, other, first_arm, other, *warm]):
        phase = "first" if i == 0 else ("warmup" if i < 4 else "warm")
        trial = f"round-{1 + block % 4}-js-{phase}-small-{10000 + block * 100 + i}"
        yield {
            "request_id": trial,
            "mode": arm,
            "block": block + 1,
            "phase": phase,
            "pair": (i - 4) // 2 + 1 if i >= 4 else None,
        }


def prepared(preflight):
    plan, parent = read_json(PLAN), read_json(PARENT)
    require(
        digest(PARENT) == plan["parent_receipt_sha256"] and parent["completed"], "unexpected prior study"
    )
    require(
        preflight["plan_sha256"] == digest(PLAN)
        and preflight["proxy_sha256"] == digest(PROXY)
        and preflight["control_sha256"] == digest(CHECK),
        "preflight instrumentation changed",
    )
    body = payload()
    require(
        len(body) == plan["payload_bytes"]
        and hot.oracle(body) == plan["matches"]
        and sha256(body).hexdigest() == preflight["payload_sha256"],
        "wrong workload",
    )
    module = first.matched_module(first.PINNED_SOURCE.read_bytes())
    require(
        sha256(module).hexdigest() == preflight["module_sha256"] == parent["preflight"]["module_sha256"]
        and preflight["same_length_control"] == {"scan": 0, "skip": plan["matches"]},
        "wrong matched control",
    )
    delayed = preflight["delayed_proxy_controls"]
    require(len(delayed) == 2, "local proxy timing controls missing")
    for n, (mark, mode) in enumerate(zip(delayed, ARMS, strict=True)):
        require(
            mark["trial"] == f"round-1-js-warm-small-{10000 + n}"
            and mark["mode"] == mode
            and mark["status"] == 200
            and mark["response_bytes"] > 0
            and mark["fetch_headers_ns"] >= 30_000_000
            and mark["drain_ns"] >= 20_000_000
            and mark["upstream_ns"] == mark["fetch_headers_ns"] + mark["drain_ns"]
            and mark["total_ns"] == mark["prepare_ns"] + mark["upstream_ns"],
            "local delayed segment control failed",
        )
    return plan, parent


def preflight(out):
    env = dict(os.environ, CI="1", WRANGLER_SEND_METRICS="false")
    binary = wrangler("rust-worker-d1", env, False)
    body = payload()
    module = first.matched_module(first.PINNED_SOURCE.read_bytes())
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        fixture = folder / "fixture"
        fixture.mkdir()
        (fixture / "entry.js").write_bytes(module)
        write_json(fixture / "wrangler.json", dict(hot.cfg("small-warm-local", "entry.js"), no_bundle=True))
        with local_worker(binary, fixture, env, folder / "run.log", "--inspector-port", "0") as port:
            call = partial(request, port)
            version = expect_json(call("/which"), 200)["version"]
            control = first.control(call, version, body)
            result = subprocess.run(
                ["node", str(CHECK), f"http://127.0.0.1:{port}", body.hex()],
                env=env,
                cwd=folder,
                capture_output=True,
                text=True,
                check=True,
                timeout=30,
            )
        rec = {
            "at": hot.timestamp(),
            "toolchain": versions(binary, folder, env),
            "plan_sha256": digest(PLAN),
            "proxy_sha256": digest(PROXY),
            "control_sha256": digest(CHECK),
            "module_sha256": sha256(module).hexdigest(),
            "payload_sha256": sha256(body).hexdigest(),
            "same_length_control": control,
            "delayed_proxy_controls": json.loads(result.stdout),
        }
    prepared(rec)
    require(not out.exists(), "choose an unused preflight path")
    write_json(out, rec)
    print("Both matched arms and both delayed proxy segments passed local workerd checks.")


def join_proxy(rows, filename):
    measurements = [json.loads(s) for s in filename.read_text().splitlines()]
    by_id = {m["trial"]: m for m in measurements}
    require(len(by_id) == len(measurements), "duplicate proxy trial")
    for row in rows:
        require(row["request_id"] in by_id, "missing proxy trial " + row["request_id"])
        row["proxy"] = by_id[row["request_id"]]


def spans(row):
    p = row["proxy"]
    require(
        p["trial"] == row["request_id"]
        and p["mode"] == row["mode"]
        and p["status"] == 200
        and p["response_bytes"] > 0,
        "proxy trial identity mismatch",
    )
    require(
        all(type(p[k]) is int and p[k] >= 0 for k in SPAN_NS)
        and p["upstream_ns"] == p["fetch_headers_ns"] + p["drain_ns"]
        and p["total_ns"] == p["prepare_ns"] + p["upstream_ns"],
        "invalid proxy span arithmetic",
    )
    # The client encloses the callback; allow only the client's 0.0001 ms rounding.
    require(row["latency_ms"] + 0.0001 >= p["total_ns"] / 1e6, "proxy span exceeds enclosing client time")
    return {k.removesuffix("_ns") + "_ms": v / 1e6 for k, v in p.items() if k in SPAN_NS}


def narrowest(row, limit):
    measured = spans(row)
    phases = [k.removesuffix("_ns") for k in PHASE_NS if measured[k.removesuffix("_ns") + "_ms"] > limit]
    if phases:
        return phases
    if measured["upstream_ms"] > limit:
        return ["upstream_round_trip"]
    if measured["total_ms"] > limit:
        return ["proxy_total"]
    return ["client_envelope_only"]


def distribution(rows):
    metrics = {
        "client_ms": [r["latency_ms"] for r in rows],
        "worker_cpu_ms": [r["cpu_ms"] for r in rows],
        "worker_wall_ms": [r["wall_ms"] for r in rows],
    }
    for key in spans(rows[0]):
        metrics[key] = [spans(r)[key] for r in rows]
    return {key: hot.distribution(values) for key, values in metrics.items()}


def analyze(rec):
    plan, parent = prepared(rec["preflight"])
    require(
        rec["plan"] == plan
        and rec["twins"] == parent["twins"]
        and rec["transport"] == parent["transport"] == "remote-service-binding"
        and rec["original_sha256"] == digest(first.ORIGINAL)
        and rec["worker"] == parent["worker"]
        and rec["previous_version"] == parent["restored"]["version"],
        "wrong study provenance",
    )
    blocks = plan["blocks"]
    limit = plan["warm_client_p95_max_ms"]
    require(len(rec["blocks"]) == blocks, "incomplete warm block cohort")
    require(
        rec["controls"]
        == [{"version": v, "outputs": {"scan": 0, "skip": plan["matches"]}} for v in rec["twins"]],
        "missing hosted distinguishing control",
    )
    per_block, warm, misses, first_rows, warmups, differences = [], [], [], [], [], []
    for b, rows in enumerate(rec["blocks"]):
        scheduled = list(schedule(plan, b))
        require(len(rows) == len(scheduled), "missing scheduled trial")
        version = rec["twins"][b % 2]
        for r, item in zip(rows, scheduled, strict=True):
            require(all(r[k] == v for k, v in item.items()), "wrong scheduled block, phase or arm")
            require(
                r["version"] == version
                and r["variant"] == "js"
                and r["bytes"] == plan["payload_bytes"]
                and r["matches"] == plan["matches"]
                and r["ordinal"] > 0
                and r["isolate"]
                and r["colo"],
                "invalid guest identity or oracle result",
            )
            t = r["trace"]
            require(
                t["version"] == version
                and t["trial"] == r["request_id"]
                and t["outcome"] == "ok"
                and t["timestamp_ms"] > 0
                and t["cpu_ms"] == r["cpu_ms"]
                and r["tail_subscription"] in (1, 2)
                and all(
                    type(r[k]) in (float, int) and math.isfinite(r[k]) and r[k] >= 0
                    for k in ("wall_ms", "cpu_ms", "latency_ms")
                ),
                "invalid Worker trace or client duration",
            )
            spans(r)
        first_rows.append(rows[0])
        warmups.extend(rows[1:4])
        timed = rows[4:]
        warm.extend(timed)
        deltas = []
        for a, k in zip(timed[::2], timed[1::2], strict=True):
            diff = a["latency_ms"] - k["latency_ms"]
            deltas.append(diff if a["mode"] == "scan" else -diff)
        differences.append(median(deltas))
        groups = {}
        for arm in ARMS:
            group = [r for r in timed if r["mode"] == arm]
            over = [r for r in group if r["latency_ms"] > limit]
            groups[arm] = {
                "n": len(group),
                "p95_pass": hot.distribution([r["latency_ms"] for r in group])["p95"] <= limit,
                "over_budget": len(over),
                "metrics": distribution(group),
            }
            for row in over:
                misses.append(
                    {
                        "block": b + 1,
                        "arm": arm,
                        "trial": row["request_id"],
                        "colo": row["colo"],
                        "ordinal": row["ordinal"],
                        "isolate": row["isolate"],
                        "version": version,
                        "client_ms": row["latency_ms"],
                        "proxy_ms": spans(row),
                        "worker_wall_ms": row["wall_ms"],
                        "worker_cpu_ms": row["cpu_ms"],
                        "intervals_over_200_ms": narrowest(row, limit),
                    }
                )
        per_block.append(
            {"block": b + 1, "arms": groups, "median_scan_minus_skip_ms": round(median(deltas), 4)}
        )
    arms = {}
    for mode in ARMS:
        group = [r for r in warm if r["mode"] == mode]
        over = sum(r["latency_ms"] > limit for r in group)
        metrics = distribution(group)
        arms[mode] = {
            "n": len(group),
            "metrics": metrics,
            "p95_pass": metrics["client_ms"]["p95"] <= limit,
            "over_budget": over,
            "rate_wilson_95": first.wilson(over, len(group)),
            "blocks_over_p95": sum(not b["arms"][mode]["p95_pass"] for b in per_block),
            "ordinal_one": sum(r["ordinal"] == 1 for r in group),
            "colos": dict(Counter(r["colo"] for r in group)),
        }
    return {
        "arms": arms,
        "blocks": per_block,
        "exceedances": misses,
        "first": {"n": len(first_rows), "metrics": distribution(first_rows)},
        "warmup": {"n": len(warmups), "metrics": distribution(warmups)},
        "paired_block_median_ms": round(median(differences), 4),
        "paired_block_median_interval_95_ms": [round(min(differences), 4), round(max(differences), 4)],
        "outcome": "individual warm exceedance observed" if misses else "bounded non-reproduction",
    }


def hosted(pre, receipt, target, approved, previous):
    validate_target(target, approved)
    plan, parent = prepared(pre)
    require(
        approved == parent["worker"]
        and target["probe_transport"] == parent["transport"] == "remote-service-binding"
        and previous == parent["restored"]["version"],
        "unexpected target or baseline",
    )
    env = dict(
        os.environ, CI="1", WRANGLER_SEND_METRICS="false", CLOUDFLARE_ACCOUNT_ID=target["account_id"]
    )
    binary = wrangler("rust-worker-d1", env, False)
    require(
        versions(binary, ROOT, env) == pre["toolchain"] == parent["preflight"]["toolchain"],
        "runtime pins changed",
    )
    api = first.staging_api()
    base = f"/accounts/{target['account_id']}/workers"
    deployments = base + "/scripts/" + approved + "/deployments"
    current = active_versions(api, target)
    require(active(current) == previous, "staging baseline changed")
    twins = parent["twins"]
    readbacks = []
    for version in twins:
        src = api("GET", base + "/workers/" + approved + "/versions/" + version + "?include=modules")
        require(
            src["id"] == version
            and src["compatibility_date"] == hot.DATE
            and not src.get("compatibility_flags")
            and src["bindings"] == [{"type": "version_metadata", "name": "VERSION"}]
            and len(src["modules"]) == 1
            and src["modules"][0]["name"] == "entry.js",
            "unexpected twin version",
        )
        module = src["modules"][0]
        module_hash = sha256(base64.b64decode(module["content_base64"], validate=True)).hexdigest()
        require(module_hash == pre["module_sha256"], "unexpected hosted module bytes")
        readbacks.append(
            {
                "version": version,
                "entry_sha256": module_hash,
                "compatibility_date": src["compatibility_date"],
            }
        )
    rec = {
        "schema": 1,
        "scenario": "hosted-small-warm-path",
        "started_at": hot.timestamp(),
        "worker": approved,
        "previous_version": previous,
        "original_sha256": digest(first.ORIGINAL),
        "twins": twins,
        "readbacks": readbacks,
        "transport": parent["transport"],
        "plan": plan,
        "preflight": pre,
        "controls": [],
        "blocks": [],
        "activations": [],
        "completed": False,
    }
    receipt.touch(exist_ok=False)

    def save():
        save_journal(receipt, rec)

    save()

    def switch(version, purpose):
        nonlocal current
        require(active_versions(api, target) == current, "staging deployment changed independently")
        rec["pending_version"] = version
        save()
        reply = api(
            "POST",
            deployments,
            {
                "strategy": "percentage",
                "versions": [{"version_id": version, "percentage": 100}],
                "annotations": {"workers/message": "Small warm latency: " + purpose},
            },
        )
        state = active_versions(api, target)
        require(
            active(state) == version and state["deployment_id"] == reply["id"],
            "deployment identity mismatch",
        )
        current = state
        rec["activations"].append(
            {"version": version, "deployment_id": reply["id"], "purpose": purpose, "at": hot.timestamp()}
        )
        del rec["pending_version"]
        save()

    body = payload()
    row_key = read_json(receipt("wasm-deploy", "worker-p0/staging-provision.json"))["final_readback"]["d1_record"][
        "key"
    ]
    with tempfile.TemporaryDirectory(prefix="warm-", dir="/tmp") as tmp:
        scratch = Path(tmp)
        proxy_log = scratch / "timings.jsonl"
        proxy_env = dict(env, WASM_WARM_PROXY_LOG=str(proxy_log))
        cfg = scratch / "tail.json"
        write_json(
            cfg, {"name": approved, "account_id": target["account_id"], "compatibility_date": hot.DATE}
        )
        with staging_client(target, binary, scratch, proxy_env) as call:
            identity = expect_json(call("/version"), 200)
            row = expect_json(call("/records/" + row_key), 200)
            require(
                identity == parent["restored"]["identity"] and row == parent["restored"]["d1_record"],
                "D1 baseline differs",
            )
            rec["baseline"] = {"identity": identity, "d1_record": row}
            save()
            try:
                with ExitStack() as stack:
                    streams = []
                    for number in (1, 2):
                        log = scratch / f"tail-{number}.json"
                        out = stack.enter_context(log.open("w"))
                        err = stack.enter_context((scratch / f"tail-{number}.err").open("w"))
                        proc = stack.enter_context(
                            worker(
                                [binary, "tail", approved, "--config", str(cfg), "--format", "json"],
                                scratch,
                                env,
                                out,
                                stderr=err,
                            )
                        )
                        streams.append((proc, log))
                    for b in range(plan["blocks"]):
                        version = twins[b % 2]
                        switch(version, f"block {b + 1}")
                        first.wait_identity(call, "/which", {"variant": "js", "version": version})
                        first.ready_tails(streams, call, version)
                        rows = []
                        rec["blocks"].append(rows)
                        for item in schedule(plan, b):
                            time.sleep(plan["pause_seconds"])
                            obs = first.diagnostic_request(
                                call, version, item["mode"], body, plan["matches"], item["request_id"]
                            )
                            rows.append(dict(obs, **{k: item[k] for k in ("phase", "block", "pair")}))
                        save()
                        join_proxy(rows, proxy_log)
                        first.collect_events(streams, rows, version)
                        if b < 2:
                            rec["controls"].append(
                                {"version": version, "outputs": first.control(call, version, body)}
                            )
                        save()
                        print(
                            f"Block {b + 1}/{plan['blocks']}: {len(rows)} client/proxy/Worker joins.",
                            flush=True,
                        )
                rec["analysis"] = analyze(rec)
            except BaseException as error:
                rec["error"] = str(error)[:1000]
                raise
            finally:
                save()
                live = active_versions(api, target)
                if live != current:
                    require(
                        active(live) == rec.get("pending_version"),
                        "independent deployment detected during recovery",
                    )
                    current = live
                if active(current) != previous:
                    switch(previous, "restore original D1 staging")
                first.wait_identity(call, "/version", identity)
                require(
                    active(active_versions(api, target)) == previous
                    and expect_json(call("/records/" + row_key), 200) == row,
                    "traffic or D1 recovery failed",
                )
                rec["restored"] = {
                    "version": previous,
                    "traffic_percent": 100,
                    "identity": identity,
                    "d1_record": row,
                    "at": hot.timestamp(),
                }
                rec["completed"] = "analysis" in rec and "error" not in rec
                save()


def verify(receipt):
    rec = read_json(receipt)
    parent = read_json(PARENT)
    analysis = analyze(rec)
    require(
        rec["completed"] and not rec.get("error") and analysis == rec["analysis"],
        "incomplete or altered analysis",
    )
    require(
        rec["readbacks"]
        == [
            {
                "version": v,
                "entry_sha256": rec["preflight"]["module_sha256"],
                "compatibility_date": hot.DATE,
            }
            for v in parent["twins"]
        ],
        "module readback differs",
    )
    expected = [(parent["twins"][b % 2], f"block {b + 1}") for b in range(rec["plan"]["blocks"])]
    expected.append((rec["previous_version"], "restore original D1 staging"))
    require(
        [(a["version"], a["purpose"]) for a in rec["activations"]] == expected
        and len({a["deployment_id"] for a in rec["activations"]}) == len(expected),
        "activation schedule mismatch",
    )
    require(
        rec["restored"]["traffic_percent"] == 100
        and rec["restored"]["version"] == rec["previous_version"]
        and all(
            rec["restored"][k] == rec["baseline"][k] == parent["restored"][k]
            for k in ("identity", "d1_record")
        ),
        "baseline recovery differs",
    )
    print(
        f"{len(rec['blocks'])} blocks, {sum(a['n'] for a in analysis['arms'].values())} warm requests; {analysis['outcome']}."
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="action", required=True)
    sub.add_parser("preflight").add_argument("output", type=Path)
    stage = sub.add_parser("hosted")
    stage.add_argument("preflight", type=Path)
    stage.add_argument("receipt", type=Path)
    stage.add_argument("--target", required=True, type=Path)
    stage.add_argument("--approve-worker", required=True)
    stage.add_argument("--expected-version", required=True)
    sub.add_parser("verify").add_argument("receipt", type=Path)
    args = cli.parse_args()
    if args.action == "preflight":
        preflight(args.output)
    elif args.action == "hosted":
        hosted(
            read_json(args.preflight),
            args.receipt,
            read_json(args.target),
            args.approve_worker,
            args.expected_version,
        )
        verify(args.receipt)
    else:
        verify(args.receipt)


if __name__ == "__main__":
    main()
