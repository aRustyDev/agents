"""Investigate first-request latency on the dedicated private Workers benchmark service."""

import argparse
import base64
import json
import os
import tempfile
import time
from collections import Counter
from contextlib import ExitStack
from functools import partial
from hashlib import sha256
from math import comb, sqrt
from pathlib import Path
from statistics import median
from urllib.parse import urlsplit
from uuid import UUID

import hosted_hot_path as hot
from hosted_rollback import active, staging_client, tail_entries, validate_target
from signed_worker import active_versions, api_client, save_journal
from layout import receipt
from sources import ROOT, read_json, write_json
from worker_scenarios import digest, expect_json, local_worker, require, versions, wrangler

from examples import request, worker

PLAN = hot.FIXTURE / "first-request-protocol.json"
ORIGINAL = receipt("wasm-tuning", "worker-p0/hosted-hot-path.json")
PINNED_SOURCE = hot.FIXTURE / "pinned-scanner.js"
ARMS = ("scan", "skip")


def matched_module(source):
    plan = read_json(PLAN)
    require(sha256(source).hexdigest() == plan["source_js_sha256"], "expected the tested scanner bundle")
    text = source.decode()
    counts = {len(data): hot.oracle(data) for data in hot.workloads(read_json(hot.PROTOCOL)).values()}
    lookup = (
        " : ".join(f"bytes.length === {size} ? {count}" for size, count in sorted(counts.items())) + " : 0"
    )
    old_call = "const matches = await scan(bytes);"
    old_field = "ordinal: invocation,"
    require(text.count(old_call) == text.count(old_field) == 1, "unexpected pinned handler layout")
    shared = 'const mode = request.headers.get("x-request-id") === "skip" ? "skip" : "scan";'
    call = f'const matches = await (mode === "skip" ? ({lookup}) : scan(bytes));'
    return (
        text.replace(old_call, shared + "\n      " + call).replace(old_field, "mode, " + old_field).encode()
    )


def diagnostic_request(call, version, arm, data, expected, rid):
    headers = {"content-type": "application/octet-stream", "x-request-id": arm}
    started = time.perf_counter_ns()
    obs = expect_json(call("/scan/" + rid, "POST", data, headers), 200)
    require(
        (obs["version"], obs["variant"], obs["mode"], obs["bytes"], obs["matches"])
        == (version, "js", arm, len(data), expected),
        "wrong route, arm or output: " + rid,
    )
    obs.update(latency_ms=round((time.perf_counter_ns() - started) / 1e6, 4), request_id=rid)
    return obs


def control(call, version, data):
    # The bytes have the fixture length but contain zero matches. Only the no-op returns the fixed answer.
    changed = b"x" * len(data)
    return {
        arm: diagnostic_request(
            call, version, arm, changed, 0 if arm == "scan" else hot.oracle(data), "same-length-control"
        )["matches"]
        for arm in ARMS
    }


def prepare(source_path, out, binary, env):
    out.mkdir(parents=True, exist_ok=False)
    if source_path.is_dir():
        source_path = source_path / "js/dist/entry.js"
    source = source_path.read_bytes()
    module = matched_module(source)
    (out / "entry.js").write_bytes(module)
    cfg = hot.cfg("matched-scan-local", "entry.js")
    write_json(out / "wrangler.json", dict(cfg, no_bundle=True))
    bodies = hot.workloads(read_json(hot.PROTOCOL))
    with (
        tempfile.TemporaryDirectory() as tmp,
        local_worker(binary, out, env, Path(tmp) / "local.log", "--inspector-port", "0") as port,
    ):
        call = partial(request, port)
        version = expect_json(call("/which"), 200)["version"]
        for data in bodies.values():
            for arm in ARMS:
                diagnostic_request(call, version, arm, data, hot.oracle(data), "local")
        different = control(call, version, bodies["large"])
    write_json(
        out / "preflight.json",
        {
            "at": hot.timestamp(),
            "plan_sha256": digest(PLAN),
            "source_sha256": sha256(source).hexdigest(),
            "module_sha256": sha256(module).hexdigest(),
            "toolchain": versions(binary, out, env),
            "same_length_control": different,
        },
    )


def wait_identity(call, path, expected):
    for _ in range(60):
        reply = call(path)
        if reply["status"] == 200 and json.loads(reply["body"]) == expected:
            return
        time.sleep(1)
    raise RuntimeError(f"staging route did not serve expected {path} identity")


def ready_tails(streams, call, version):
    # A reused immutable version can have older /health events in this same subscription.
    # Count newly delivered events for this activation before sending its first workload POST.
    def markers(log):
        return {
            trace["eventTimestamp"]
            for trace in tail_entries(log.read_text())
            if (trace.get("scriptVersion") or {}).get("id") == version
            and urlsplit((trace.get("event") or {}).get("request", {}).get("url", "")).path == "/health"
        }

    before = [markers(log) for proc, log in streams]
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        require(all(proc.poll() is None for proc, log in streams), "tail subscription exited")
        require(call("/health")["status"] == 200, "readiness probe failed")
        time.sleep(1.15)
        if all(len(markers(log) - prior) >= 2 for (_, log), prior in zip(streams, before, strict=True)):
            return
    raise RuntimeError("missing fresh version-scoped readiness in both subscriptions")


def collect_events(streams, rows, version):
    pending = {row["request_id"]: row for row in rows}
    deadline = time.monotonic() + 45
    while pending and time.monotonic() < deadline:
        for index, (_, log) in enumerate(streams):
            for trace in tail_entries(log.read_text()):
                event = hot.cpu_event(trace)
                if not event or event["trial"] not in pending:
                    continue
                require(
                    event["version"] == version
                    and event["outcome"] == "ok"
                    and type(event["cpu_ms"]) in (int, float)
                    and event["cpu_ms"] >= 0,
                    "invalid tail event",
                )
                row = pending.pop(event["trial"])
                row.update(
                    trace=event,
                    cpu_ms=event["cpu_ms"],
                    wall_ms=trace.get("wallTime"),
                    tail_subscription=index + 1,
                )
        if pending:
            time.sleep(0.5)
    require(not pending, "missing version-correlated CPU events: " + ", ".join(sorted(pending)))


def staging_api():
    connection = api_client()

    def call(method, path, data=None):
        nonlocal connection
        try:
            return connection(method, path, data)
        except RuntimeError as error:
            # Refresh only after a definitive unauthorized response. Never replay an ambiguous POST.
            if "HTTP 401," not in str(error):
                raise
            connection = api_client()
            return connection(method, path, data)

    return call


def recover(target, approved, receipt):
    """Restore the baseline only if the last journaled study version is still serving."""
    validate_target(target, approved)
    rec, original = read_json(receipt), read_json(ORIGINAL)
    previous = original["restored"]["version"]
    require(
        rec["previous_version"] == previous
        and rec["worker"] == approved == original["target_worker"]
        and rec["original_sha256"] == digest(ORIGINAL)
        and rec.get("baseline")
        and not rec["completed"],
        "recovery journal does not match staging",
    )
    api = staging_api()
    current = active(active_versions(api, target))
    last_version = rec["activations"][-1]["version"] if rec["activations"] else previous
    require(
        current in (previous, last_version, rec.get("pending_version")),
        "active staging release differs from the journal",
    )
    if current != previous:
        path = f"/accounts/{target['account_id']}/workers/scripts/{approved}/deployments"
        reply = api(
            "POST",
            path,
            {
                "strategy": "percentage",
                "versions": [{"version_id": previous, "percentage": 100}],
                "annotations": {
                    "workers/message": "Restore D1 baseline after interrupted first-request study"
                },
            },
        )
        rec["activations"].append(
            {
                "version": previous,
                "deployment_id": reply["id"],
                "at": hot.timestamp(),
                "purpose": "restore interrupted study",
            }
        )
        save_journal(receipt, rec)
    require(active(active_versions(api, target)) == previous, "baseline traffic recovery failed")
    env = dict(
        os.environ, WRANGLER_SEND_METRICS="false", CI="1", CLOUDFLARE_ACCOUNT_ID=target["account_id"]
    )
    binary = wrangler("rust-worker-d1", env, False)
    with (
        tempfile.TemporaryDirectory(prefix="wasmfirst-recover-") as tmp,
        staging_client(target, binary, Path(tmp), env) as call,
    ):
        wait_identity(call, "/version", rec["baseline"]["identity"])
        key = read_json(receipt("wasm-deploy", "worker-p0/staging-provision.json"))["final_readback"]["d1_record"][
            "key"
        ]
        row = expect_json(call("/records/" + key), 200)
        require(
            row == rec["baseline"]["d1_record"] == original["restored"]["d1_record"],
            "D1 readback differs",
        )
        rec["restored"] = {
            "at": hot.timestamp(),
            "version": previous,
            "traffic_percent": 100,
            "identity": rec["baseline"]["identity"],
            "d1_record": row,
        }
        save_journal(receipt, rec)
        print("Original staging deployment and D1 record verified.")


def execute(prepared, target, approved, previous, receipt):
    validate_target(target, approved)
    require(target.get("probe_transport") == "remote-service-binding", "expected private staging binding")
    original, plan, parent = read_json(ORIGINAL), read_json(PLAN), read_json(hot.PROTOCOL)
    local = read_json(prepared / "preflight.json")
    require(
        previous == original["restored"]["version"] and approved == original["target_worker"],
        "wrong recovery target",
    )
    require(
        local["plan_sha256"] == digest(PLAN) and digest(hot.PROTOCOL) == plan["parent_protocol_sha256"],
        "preflight protocol differs",
    )
    env = dict(
        os.environ, WRANGLER_SEND_METRICS="false", CI="1", CLOUDFLARE_ACCOUNT_ID=target["account_id"]
    )
    binary = wrangler("rust-worker-d1", env, False)
    require(versions(binary, prepared, env) == local["toolchain"], "local runtime pins changed")
    api = staging_api()
    worker_path = f"/accounts/{target['account_id']}/workers"
    version_path = worker_path + "/workers/" + approved + "/versions"
    deploy_path = worker_path + "/scripts/" + approved + "/deployments"
    source = api("GET", version_path + "/" + original["versions"]["js"] + "?include=modules")
    modules = source["modules"]
    require(len(modules) == 1 and modules[0]["name"] == "entry.js", "unexpected scanner module inventory")
    body = matched_module(base64.b64decode(modules[0]["content_base64"], validate=True))
    require(
        sha256(body).hexdigest() == local["module_sha256"] and body == (prepared / "entry.js").read_bytes(),
        "prepared diagnostic module differs from deployed scanner derivation",
    )
    require(
        source["compatibility_date"] == hot.DATE
        and not source.get("compatibility_flags")
        and source["bindings"] == [{"name": "VERSION", "type": "version_metadata"}],
        "unexpected original JS settings",
    )

    def state():
        return active(active_versions(api, target))

    require(state() == previous, "staging active version differs from approved baseline")
    bodies = hot.workloads(parent)
    data = bodies["large"]
    expected = hot.oracle(data)
    rec = {
        "schema": 1,
        "scenario": "hosted-first-request",
        "started_at": hot.timestamp(),
        "plan": plan,
        "plan_sha256": digest(PLAN),
        "original_sha256": digest(ORIGINAL),
        "worker": approved,
        "transport": target["probe_transport"],
        "telemetry": "Two live tail subscriptions. Observe two new version-scoped /health timestamps in each after every switch. Match one exact trial and version event per timed POST. Never replace a missing measurement.",
        "preflight": local,
        "versions": original["versions"],
        "previous_version": previous,
        "twins": [],
        "activations": [],
        "diagnostic": [],
        "gate_samples": [],
        "controls": [],
        "completed": False,
    }
    receipt.touch(exist_ok=False)

    def save():
        save_journal(receipt, rec)

    save()
    current = previous
    pending = None

    def switch(version, purpose):
        nonlocal current, pending
        require(state() == current, "staging traffic changed independently")
        require(version != current, "scheduled activation repeats current version")
        pending = version
        rec["pending_version"] = version
        save()
        result = api(
            "POST",
            deploy_path,
            {
                "strategy": "percentage",
                "versions": [{"version_id": version, "percentage": 100}],
                "annotations": {"workers/message": "First request study: " + purpose},
            },
        )
        require(state() == version, "deployment readback mismatch")
        current, pending = version, None
        rec.pop("pending_version", None)
        rec["activations"].append(
            {"version": version, "deployment_id": result["id"], "at": hot.timestamp(), "purpose": purpose}
        )
        save()

    with tempfile.TemporaryDirectory(
        prefix="wasmfirst-", dir="/private/tmp" if Path("/private/tmp").exists() else None
    ) as tmp:
        scratch = Path(tmp)
        cfg = scratch / "tail-config.json"
        write_json(
            cfg, {"name": approved, "account_id": target["account_id"], "compatibility_date": hot.DATE}
        )
        with staging_client(target, binary, scratch, env) as call:
            identity = expect_json(call("/version"), 200)
            record_key = read_json(receipt("wasm-deploy", "worker-p0/staging-provision.json"))["final_readback"][
                "d1_record"
            ]["key"]
            row_path = "/records/" + record_key
            row = expect_json(call(row_path), 200)
            require(
                identity == original["restored"]["identity"] and row == original["restored"]["d1_record"],
                "wrong baseline release or D1 record",
            )
            rec["baseline"] = {"identity": identity, "d1_record": row}
            try:
                module = dict(modules[0], content_base64=base64.b64encode(body).decode())
                for label in ("a", "b"):
                    blob = {
                        "main_module": "entry.js",
                        "compatibility_date": hot.DATE,
                        "compatibility_flags": [],
                        "bindings": source["bindings"],
                        "modules": [module],
                        "annotations": {
                            "workers/message": "Matched scanner/no-op twin "
                            + label
                            + " protocol "
                            + rec["plan_sha256"]
                        },
                    }
                    new = api("POST", version_path, blob)
                    version = str(UUID(new["id"]))
                    rec["twins"].append(version)
                    save()
                    readback = api("GET", version_path + "/" + version + "?include=modules")
                    require(
                        readback["id"] == version
                        and readback["modules"] == [module]
                        and readback["bindings"] == source["bindings"]
                        and readback["compatibility_date"] == hot.DATE
                        and not readback.get("compatibility_flags"),
                        "diagnostic module readback differs",
                    )
                with ExitStack() as stack:
                    streams = []
                    for index in (1, 2):
                        log = scratch / f"tail-{index}.json"
                        stdout = stack.enter_context(log.open("w"))
                        stderr = stack.enter_context((scratch / f"tail-{index}.err").open("w"))
                        proc = stack.enter_context(
                            worker(
                                [binary, "tail", approved, "--config", str(cfg), "--format", "json"],
                                scratch,
                                env,
                                stdout,
                                stderr=stderr,
                            )
                        )
                        streams.append((proc, log))
                    for epoch, order in enumerate(parent["order"]):
                        for pair in range(
                            epoch * plan["pairs_per_epoch"], (epoch + 1) * plan["pairs_per_epoch"]
                        ):
                            first = plan["first_arm_by_pair"][pair]
                            opposite = "skip" if first == "scan" else "scan"
                            for position, arm in enumerate((first, opposite)):
                                version = rec["twins"][position]
                                switch(version, f"pair {pair + 1} position {position + 1}")
                                wait_identity(call, "/which", {"variant": "js", "version": version})
                                ready_tails(streams, call, version)
                                group = []
                                for offset, mode in enumerate(
                                    (arm, "skip" if arm == "scan" else "scan", arm)
                                ):
                                    phase = "warm" if offset else "first"
                                    rid = f"round-{epoch + 1}-js-{phase}-large-{100 + 6 * pair + 3 * position + offset}"
                                    time.sleep(plan["pause_seconds"])
                                    obs = diagnostic_request(call, version, mode, data, expected, rid)
                                    group.append(dict(obs, phase=phase, pair=pair, position=position))
                                rec["diagnostic"].extend(group)
                                save()
                                collect_events(streams, group, version)
                                if pair == 0:
                                    rec["controls"].append(
                                        {"version": version, "outputs": control(call, version, data)}
                                    )
                                save()
                            print(f"pair {pair + 1}/{plan['pairs']} complete", flush=True)
                        for lang in order:
                            version = original["versions"][lang]
                            switch(version, f"gates round {epoch + 1} {lang}")
                            wait_identity(call, "/which", {"variant": lang, "version": version})
                            ready_tails(streams, call, version)
                            group = hot.measure_block(call, lang, version, epoch, parent, bodies)
                            rec["gate_samples"].extend(group)
                            save()
                            collect_events(streams, group, version)
                            save()
                            print(f"gate round {epoch + 1}: {lang}, {len(group)} timed", flush=True)
                js = original["versions"]["js"]
                if current != js:
                    switch(js, "separate CPU profile")
                wait_identity(call, "/which", {"variant": "js", "version": js})
                rec["profile"] = hot.profile_js(
                    call,
                    js,
                    target,
                    binary,
                    scratch,
                    env,
                    data,
                    receipt.with_suffix(".pprof.gz"),
                    warm_seconds=25,
                )
                save()
                rec.update(analyze(rec))
            except BaseException as error:
                rec["error"] = str(error)[:1200]
                raise
            finally:
                save()
                live = state()
                require(
                    live in (previous, current, pending),
                    "independent traffic detected; inspect before recovery",
                )
                if live != previous:
                    current = live
                    switch(previous, "restore original D1 staging")
                wait_identity(call, "/version", identity)
                require(
                    state() == previous and expect_json(call(row_path), 200) == row,
                    "staging or D1 recovery failed",
                )
                rec["restored"] = {
                    "at": hot.timestamp(),
                    "version": previous,
                    "traffic_percent": 100,
                    "identity": identity,
                    "d1_record": row,
                }
                rec["completed"] = "decision" in rec and "error" not in rec
                save()


def wilson(hits, n):
    z = 1.959963984540054
    rate = hits / n
    denom = 1 + z * z / n
    middle = (rate + z * z / (2 * n)) / denom
    radius = z * sqrt(rate * (1 - rate) / n + z * z / (4 * n * n)) / denom
    return [round(max(0, middle - radius), 6), round(min(1, middle + radius), 6)]


def paired_stats(pairs, limit):
    differences = sorted(s["latency_ms"] - k["latency_ms"] for s, k in pairs)
    n = len(pairs)
    k = max(k for k in range(1, n // 2 + 1) if 2 * sum(comb(n, j) for j in range(k)) <= 0.05 * 2**n)
    scan_only = sum(s["latency_ms"] > limit >= t["latency_ms"] for s, t in pairs)
    skip_only = sum(t["latency_ms"] > limit >= s["latency_ms"] for s, t in pairs)
    discordant = scan_only + skip_only
    p = min(1, 2 * sum(comb(discordant, j) for j in range(min(scan_only, skip_only) + 1)) / 2**discordant)
    return {
        "n": n,
        "median_scan_minus_skip_ms": round(median(differences), 4),
        "median_interval_95_ms": [round(differences[k - 1], 4), round(differences[-k], 4)],
        "scan_only_misses": scan_only,
        "skip_only_misses": skip_only,
        "both_miss": sum(min(s["latency_ms"], t["latency_ms"]) > limit for s, t in pairs),
        "exact_discordance_p": p,
    }


def arm_stats(rows, limit):
    missed = [r["request_id"] for r in rows if r["latency_ms"] > limit]
    walls = [r["wall_ms"] for r in rows if r.get("wall_ms") is not None]
    return {
        "n": len(rows),
        "latency_ms": hot.distribution([r["latency_ms"] for r in rows]),
        "cpu_ms": hot.distribution([r["cpu_ms"] for r in rows]),
        "wall_ms": hot.distribution(walls) if walls else None,
        "wall_observations": len(walls),
        "over_budget": missed,
        "over_budget_fraction": len(missed) / len(rows),
        "wilson_95": wilson(len(missed), len(rows)),
        "ordinal_one": sum(r["ordinal"] == 1 for r in rows),
        "distinct_isolates": len({r["isolate"] for r in rows}),
        "colos": dict(sorted(Counter(r.get("colo") or "unknown" for r in rows).items())),
    }


def assess_cause(first_scan, first_skip, paired):
    if first_skip["over_budget"]:
        return "shared path can exceed 500 ms without scanning"
    if not first_scan["over_budget"]:
        return "historical first-request miss not reproduced in the paired diagnostic cohort"
    if paired["exact_discordance_p"] < 0.05 and first_scan["cpu_ms"]["p50"] > first_skip["cpu_ms"]["p50"]:
        return "scanner-associated excess in this matched cohort"
    return "scanner-only exceedances observed; attribution unresolved"


def analyze(rec):
    plan, parent, old = read_json(PLAN), read_json(hot.PROTOCOL), read_json(ORIGINAL)
    require(
        rec["plan"] == plan
        and rec["plan_sha256"] == digest(PLAN)
        and rec["preflight"]["plan_sha256"] == digest(PLAN)
        and rec["preflight"]["source_sha256"] == plan["source_js_sha256"]
        and rec["transport"] == old["transport"]
        and rec["previous_version"] == old["restored"]["version"]
        and plan["parent_protocol_sha256"] == digest(hot.PROTOCOL)
        and rec["original_sha256"] == digest(ORIGINAL)
        and rec["versions"] == old["versions"],
        "unrecognized protocol or source versions",
    )
    bodies = hot.workloads(parent)
    sizes = {key: (len(body), hot.oracle(body)) for key, body in bodies.items()}
    matched = matched_module(PINNED_SOURCE.read_bytes())
    require(sha256(matched).hexdigest() == rec["preflight"]["module_sha256"], "matched module hash differs")
    require(
        rec["preflight"]["same_length_control"] == {"scan": 0, "skip": sizes["large"][1]},
        "local no-op discrimination failed",
    )
    twins = rec["twins"]
    require(
        len(set(twins)) == len(twins) == 2 and not set(twins).intersection(rec["versions"].values()),
        "invalid diagnostic twins",
    )
    require(
        rec["controls"]
        == [{"version": v, "outputs": {"scan": 0, "skip": sizes["large"][1]}} for v in twins],
        "same-length discriminating controls failed",
    )

    def check_row(r, trial, version, size):
        tr = r["trace"]
        require(
            r["request_id"] == trial
            and r["version"] == version
            and tr["trial"] == trial
            and tr["version"] == version
            and tr["outcome"] == "ok"
            and tr["cpu_ms"] == r["cpu_ms"]
            and r["cpu_ms"] >= 0
            and tr["timestamp_ms"] > 0
            and r["latency_ms"] > 0
            and r["ordinal"] >= 1
            and bool(r["isolate"])
            and (r["bytes"], r["matches"]) == sizes[size],
            "invalid timed result or trace: " + trial,
        )

    rows = rec["diagnostic"]
    require(len(rows) == 6 * plan["pairs"], "incomplete diagnostic cohort")
    pairs = []
    for pair, first in enumerate(plan["first_arm_by_pair"]):
        epoch = pair // plan["pairs_per_epoch"] + 1
        firsts = {}
        for pos, arm in enumerate((first, "skip" if first == "scan" else "scan")):
            for offset, mode in enumerate((arm, "skip" if arm == "scan" else "scan", arm)):
                i = pair * 6 + pos * 3 + offset
                r = rows[i]
                phase = "first" if offset == 0 else "warm"
                check_row(r, f"round-{epoch}-js-{phase}-large-{100 + i}", twins[pos], "large")
                require(
                    (r["phase"], r["pair"], r["position"], r["mode"], r["variant"])
                    == (phase, pair, pos, mode, "js"),
                    "wrong paired diagnostic assignment",
                )
                if phase == "first":
                    firsts[mode] = r
        pairs.append((firsts["scan"], firsts["skip"]))
    limit = plan["first_latency_limit_ms"]
    by_arm = {
        arm: {
            phase: arm_stats([r for r in rows if r["mode"] == arm and r["phase"] == phase], limit)
            for phase in ("first", "warm")
        }
        for arm in ARMS
    }
    paired = paired_stats(pairs, limit)
    gates = iter(rec["gate_samples"])
    for epoch, order in enumerate(parent["order"]):
        for lang in order:
            sequence = [("first", "large", 1)] + [
                ("warm", size, j + 1)
                for j in range(parent["samples_per_size_per_block"])
                for size in ("small", "large")
            ]
            for phase, size, num in sequence:
                r = next(gates, None)
                require(
                    r is not None
                    and (r["block"], r["variant"], r["phase"], r["size"]) == (epoch, lang, phase, size),
                    "incomplete or misordered gate cohort",
                )
                check_row(r, f"round-{epoch + 1}-{lang}-{phase}-{size}-{num}", rec["versions"][lang], size)
    require(next(gates, None) is None, "unexpected gate samples")
    return dict(
        hot.decide(parent, rec["gate_samples"], old["bundle_bytes"]),
        diagnosis={
            "by_arm": by_arm,
            "paired_first": paired,
            "interpretation": assess_cause(by_arm["scan"]["first"], by_arm["skip"]["first"], paired),
        },
    )


def verify(path):
    rec, old = read_json(path), read_json(ORIGINAL)
    computed = analyze(rec)
    require(all(rec[k] == v for k, v in computed.items()), "recorded interpretation or decision differs")
    require(
        rec["completed"]
        and not rec.get("error")
        and rec["restored"]["version"] == old["restored"]["version"]
        and rec["restored"]["traffic_percent"] == 100
        and rec["worker"] == old["target_worker"]
        and rec["baseline"] == {k: rec["restored"][k] for k in ("identity", "d1_record")}
        and rec["baseline"] == {k: old["restored"][k] for k in ("identity", "d1_record")},
        "incomplete run or missing recovery",
    )
    expected = []
    for epoch, order in enumerate(read_json(hot.PROTOCOL)["order"]):
        stride = rec["plan"]["pairs_per_epoch"]
        for pair in range(epoch * stride, (epoch + 1) * stride):
            expected.extend((v, f"pair {pair + 1} position {i + 1}") for i, v in enumerate(rec["twins"]))
        expected.extend((rec["versions"][lang], f"gates round {epoch + 1} {lang}") for lang in order)
    if expected[-1][0] != rec["versions"]["js"]:
        expected.append((rec["versions"]["js"], "separate CPU profile"))
    expected.append((rec["previous_version"], "restore original D1 staging"))
    require(
        [(a["version"], a["purpose"]) for a in rec["activations"]] == expected
        and len({a["deployment_id"] for a in rec["activations"]}) == len(expected),
        "activation schedule mismatch",
    )
    profile = rec["profile"]
    require(
        profile["version"] == rec["versions"]["js"]
        and profile["separate_from_timed_samples"]
        and profile["validated_requests"] > 0,
        "unverified profile window",
    )
    if profile["captured"]:
        require(digest(path.with_suffix(".pprof.gz")) == profile["sha256"], "profile hash mismatch")
    print(
        f"{len(rec['diagnostic'])} diagnostic, {len(rec['gate_samples'])} gate samples. {rec['decision']}. {rec['diagnosis']['interpretation']}."
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    pre = sub.add_parser("prepare")
    pre.add_argument(
        "source", type=Path, help="Pinned JS bundle or prepared four-language package directory"
    )
    pre.add_argument("out", type=Path)
    stage = sub.add_parser("hosted")
    stage.add_argument("prepared", type=Path)
    stage.add_argument("receipt", type=Path)
    stage.add_argument("--target", required=True, type=Path)
    stage.add_argument("--approve-worker", required=True)
    stage.add_argument("--expected-version", required=True)
    recovery = sub.add_parser("recover")
    recovery.add_argument("receipt", type=Path)
    recovery.add_argument("--target", required=True, type=Path)
    recovery.add_argument("--approve-worker", required=True)
    sub.add_parser("verify").add_argument("receipt", type=Path)
    args = parser.parse_args()
    if args.action == "prepare":
        env = dict(os.environ, CI="1", WRANGLER_SEND_METRICS="false")
        prepare(args.source.resolve(), args.out.resolve(), wrangler("rust-worker-d1", env, False), env)
    elif args.action == "recover":
        recover(read_json(args.target), args.approve_worker, args.receipt)
    elif args.action == "hosted":
        execute(
            args.prepared.resolve(),
            read_json(args.target),
            args.approve_worker,
            args.expected_version,
            args.receipt.resolve(),
        )
        verify(args.receipt)
    else:
        verify(args.receipt)


if __name__ == "__main__":
    main()
