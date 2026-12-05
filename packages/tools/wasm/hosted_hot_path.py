"""Build four comparable Workers and measure them on an explicitly named staging service."""
import argparse
import base64
import gzip
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from functools import partial
from hashlib import sha256
from http.client import HTTPSConnection
import json
from math import ceil
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from layout import example, receipt
from examples import check, request, worker
from hosted_rollback import active, staging_client, tail_entries, validate_target
from sources import ROOT, read_json, write_json
from worker_hot_path import batch
from worker_scenarios import digest, expect_json, local_worker, require, versions, wrangler

EXAMPLE = example("worker-hot-path")
FIXTURE = EXAMPLE / "hosted"
PROTOCOL = FIXTURE / "protocol.json"
LANGS = ("js", "rust", "go", "tinygo")
DATE = "2026-12-01"
CONTROL = b"WARN\nWARN x\nWARNX \n WARN z\nWARN \xe6\x9d\xb1\nWARN last"


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def workloads(protocol):
    return {name: batch(rows)[0] for name, rows in protocol["rows"].items()}


def oracle(data):
    return sum(line.startswith(b"WARN ") for line in data.split(b"\n"))


def scan(call, data, expected, lang, version, rid):
    start = time.perf_counter_ns()
    obs = expect_json(call("/scan/" + rid, "POST", data,
                           {"content-type": "application/octet-stream"}), 200)
    require((obs["matches"], obs["bytes"], obs["variant"], obs["version"])
            == (expected, len(data), lang, version), f"incorrect output or route for {rid}")
    obs["latency_ms"] = round((time.perf_counter_ns() - start) / 1e6, 4)
    obs["request_id"] = rid
    return obs


def controls(call, lang, version):
    for data in (b"", CONTROL):
        scan(call, data, oracle(data), lang, version, uuid4().hex)
    require(call("/scan", "POST", b"x" * (256 * 1024 + 1))["status"] == 413, "oversize accepted")


def cfg(name, main):
    return {"name": name, "main": str(main), "compatibility_date": DATE,
            "workers_dev": False, "preview_urls": False, "version_metadata": {"binding": "VERSION"}}


def files(folder):
    return {p.name: digest(p) for p in sorted(folder.iterdir()) if p.suffix in {".js", ".mjs", ".wasm"}}


def prepare(root, binary, env):
    root.mkdir(parents=True, exist_ok=False)
    protocol = read_json(PROTOCOL)
    payloads = workloads(protocol)
    result = {"protocol_sha256": digest(PROTOCOL), "prepared_at": timestamp(),
              "toolchain": versions(binary, EXAMPLE, env), "compatibility_date": DATE,
              "payloads": {k: {"sha256": sha256(v).hexdigest(), "bytes": len(v), "matches": oracle(v)}
                           for k, v in payloads.items()}, "packages": {}}
    for name, command in [("rustc", ["rustc", "--version"]), ("go", ["go", "version"]),
                          ("tinygo", ["tinygo", "version"])]:
        result["toolchain"][name] = check(command, EXAMPLE, env)
    check(["cargo", "build", "--locked", "--release", "--target", "wasm32-unknown-unknown",
           "--target-dir", str(root / "cargo")], EXAMPLE, env)
    for lang in LANGS:
        directory = root / lang
        directory.mkdir()
        source = 'import {benchmark} from ' + json.dumps(str(FIXTURE / "entry")) + ';\n'
        if lang == "js":
            source += 'import {countMatchingLines} from ' + json.dumps(str(EXAMPLE / "worker-js")) + ';\n'
            scanner = "countMatchingLines"
        else:
            source += 'import guest from "./guest.wasm";\n'
            if lang == "rust":
                shutil.copyfile(root / "cargo/wasm32-unknown-unknown/release/worker_hot_path.wasm", directory / "guest.wasm")
                source += 'import {wasmCounter} from ' + json.dumps(str(EXAMPLE / "wasm-worker")) + ';\n'
                scanner = "wasmCounter(guest)"
            else:
                for p in FIXTURE.glob("*.go"):
                    shutil.copy(p, directory)
                (directory / "go.mod").write_text("module example.invalid/logscan\n\ngo 1.27\n")
                if lang == "go":
                    check(["go", "build", "-trimpath", "-o", "guest.wasm", "."], directory,
                          dict(env, GOOS="js", GOARCH="wasm"))
                    glue = Path(check(["go", "env", "GOROOT"], directory, env)) / "lib/wasm/wasm_exec.js"
                else:
                    check(["tinygo", "build", "-target=wasm", "-buildmode=c-shared", "-o", "guest.wasm", "."], directory, env)
                    glue = Path(check(["tinygo", "env", "TINYGOROOT"], directory, env)) / "targets/wasm_exec.js"
                shutil.copy(glue, directory / "wasm_exec.js")
                source += 'import "./wasm_exec.js";\nimport {goScanner} from ' + json.dumps(str(FIXTURE / "guest")) + ';\n'
                scanner = f"goScanner(guest, {str(lang == 'tinygo').lower()})"
        (directory / "entry.ts").write_text(source + f'export default benchmark("{lang}", {scanner});\n')
        write_json(directory / "wrangler.json", cfg("wasm-scan-" + lang, "entry.ts"))
        check([binary, "deploy", "--dry-run", "--outdir", "dist"], directory, env)
        dist = directory / "dist"
        package = cfg("wasm-scan-" + lang, "entry.js")
        package.update(no_bundle=True, find_additional_modules=True,
                       rules=[{"type": "CompiledWasm", "globs": ["**/*.wasm"], "fallthrough": True}])
        write_json(dist / "wrangler.json", package)
        with local_worker(binary, dist, env, directory / "local.log", "--inspector-port", "0") as port:
            call = partial(request, port)
            identity = expect_json(call("/which"), 200)
            for data in payloads.values():
                scan(call, data, oracle(data), lang, identity["version"], uuid4().hex)
            controls(call, lang, identity["version"])
        result["packages"][lang] = {"hashes": files(dist), "local_oracle_passed": True,
                                    "config_hash": digest(dist / "wrangler.json")}
        if lang in ("go", "tinygo"):
            result["packages"][lang]["glue_sha256"] = digest(directory / "wasm_exec.js")
        print(f"{lang}: local workerd accepted both payloads and edge controls", flush=True)
    write_json(root / "preflight.json", result)


def distribution(values):
    ordered = sorted(values)
    return {f"p{q}": ordered[ceil(len(ordered) * q / 100) - 1] for q in (50, 95)}


def decide(protocol, samples, sizes):
    summaries, gates = {}, {}
    for lang in LANGS:
        groups = {}
        for group, phase, size in [("first", "first", "large"), ("small", "warm", "small"),
                                   ("large", "warm", "large")]:
            rows = [r for r in samples if (r["variant"], r["phase"], r["size"]) == (lang, phase, size)]
            per_block = 1 if phase == "first" else protocol["samples_per_size_per_block"]
            require(all(sum(r["block"] == i for r in rows) == per_block
                        for i in range(len(protocol["order"]))), f"incomplete {lang}/{group}")
            expected = (protocol["rows"][size] + 3) // 4
            require(all(r["matches"] == expected for r in rows), "output mismatch")
            elapsed = sum(r["latency_ms"] for r in rows) / 1000
            groups[group] = {"n": len(rows), "cpu_ms": distribution([r["cpu_ms"] for r in rows]),
                             "latency_ms": distribution([r["latency_ms"] for r in rows]),
                             "sequential_requests_per_s": round(len(rows) / elapsed, 2),
                             "bytes_per_s": round(sum(r["bytes"] for r in rows) / elapsed),
                             "observed_isolates": len({r["isolate"] for r in rows}),
                             "reported_colo_counts": dict(sorted(Counter(r.get("colo") or "unknown" for r in rows).items()))}
        summaries[lang] = groups
        gates[lang] = {f"{s}_warm_p95_{m}": groups[s][m + "_ms"]["p95"] <= protocol[f"{s}_warm_p95_{m}_ms_max"]
                       for s in ("small", "large") for m in ("cpu", "latency")}
        gates[lang]["first_p95_latency"] = groups["first"]["latency_ms"]["p95"] <= protocol["large_first_p95_latency_ms_max"]
    js = summaries["js"]
    for lang in LANGS[1:]:
        candidate = summaries[lang]
        for size, metric, threshold in [("large", "cpu", "large_cpu_p95_ratio_to_js_max"),
                                        ("large", "latency", "large_latency_p95_ratio_to_js_max"),
                                        ("small", "latency", "small_latency_p95_ratio_to_js_max")]:
            gates[lang][threshold] = candidate[size][metric + "_ms"]["p95"] <= js[size][metric + "_ms"]["p95"] * protocol[threshold]
        gates[lang]["large_absolute_cpu_saving"] = js["large"]["cpu_ms"]["p95"] - candidate["large"]["cpu_ms"]["p95"] >= protocol["large_cpu_p95_saving_ms_min"]
    eligible = [k for k in LANGS[1:] if all(gates[k].values())]
    eligible.sort(key=lambda k: (summaries[k]["large"]["cpu_ms"]["p95"], summaries[k]["large"]["latency_ms"]["p95"], sizes[k]["raw_bytes"]))
    decision = "port to " + eligible[0] if eligible else ("keep JS" if all(gates["js"].values()) else "no justified port; JS misses budget")
    return {"summary": summaries, "gates": gates, "decision": decision}


def await_tail(proc, path, call, version):
    # Scope the readiness event to the selected version and tail subscription.
    route = "/health"
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        require(proc.poll() is None, "tail subscription exited")
        require(call(route)["status"] == 200, "readiness failed")
        for trace in tail_entries(path.read_text()):
            req = (trace.get("event") or {}).get("request", {})
            if urlsplit(req.get("url", "")).path == route and trace.get("scriptVersion", {}).get("id") == version:
                return
        time.sleep(1)
    raise RuntimeError("readiness path did not appear in the active version's trace")


def cpu_event(trace):
    prefix = "benchmark trial "
    labels = [msg[len(prefix):] for log in trace.get("logs", []) for msg in log.get("message", [])
              if isinstance(msg, str) and msg.startswith(prefix)]
    if len(labels) != 1:
        return None
    return {"trial": labels[0], "version": trace.get("scriptVersion", {}).get("id"),
            "outcome": trace.get("outcome"), "cpu_ms": trace.get("cpuTime"),
            "timestamp_ms": trace.get("eventTimestamp")}


def correlate(path, rows, version):
    pending = {r["request_id"]: r for r in rows}
    deadline = time.monotonic() + 35
    while pending and time.monotonic() < deadline:
        for trace in tail_entries(path.read_text()):
            event = cpu_event(trace)
            if event and event["trial"] in pending:
                require(event["outcome"] == "ok" and event["version"] == version,
                        f"wrong trace identity for {event['trial']}")
                cpu = event["cpu_ms"]
                require(type(cpu) in (int, float) and cpu >= 0, "missing trace CPU time")
                pending.pop(event["trial"]).update(cpu_ms=cpu, trace=event)
        if pending:
            time.sleep(.5)
    return sorted(pending)


def measure_block(call, lang, version, index, protocol, payloads):
    rows = []

    def one(size, phase, number):
        data = payloads[size]
        # Space trials uniformly to keep the live tail below its event sampling threshold.
        time.sleep(1.15)
        rid = f"round-{index + 1}-{lang}-{phase}-{size}-{number}"
        obs = scan(call, data, oracle_counts[size], lang, version, rid)
        if phase != "warmup":
            rows.append(dict(obs, size=size, phase=phase, block=index))

    oracle_counts = {k: oracle(v) for k, v in payloads.items()}
    one(protocol["first_size"], "first", 1)
    for phase, key in [("warmup", "warmups_per_size_per_block"), ("warm", "samples_per_size_per_block")]:
        for number in range(1, protocol[key] + 1):
            for size in ("small", "large"):
                one(size, phase, number)
    controls(call, lang, version)
    return rows


def profile_js(call, version, target, binary, scratch, env, payload, output, *, warm_seconds=1, selector=None):
    # Credentials stay in process and are sent exclusively to the Cloudflare API.
    auth = subprocess.run([binary, "auth", "token", "--json"], env=env, cwd=scratch,
                          capture_output=True, timeout=30, check=False)
    require(auth.returncode == 0, "Wrangler could not obtain Workers profiling credentials")
    token = json.loads(auth.stdout)["token"]
    selector = selector or version
    route = f"/client/v4/accounts/{target['account_id']}/workers/workers/{target['worker']}/versions/{selector}/profile"

    def capture():
        conn = HTTPSConnection("api.cloudflare.com", timeout=40)
        try:
            conn.request("POST", route, json.dumps({"duration_ms": 10000, "profile_type": "cpu"}),
                         {"Authorization": "Bearer " + token, "Content-Type": "application/json"})
            response = conn.getresponse()
            body = response.read()
            if response.status != 200:
                return {"captured": False, "http_status": response.status, "api_errors": json.loads(body).get("errors", [])}
            content_type = response.getheader("Content-Type", "")
            encoding = "gzip" if body.startswith(b"\x1f\x8b") else "protobuf"
            if "json" in content_type or body.lstrip().startswith(b"{"):
                data = json.loads(body)
                result = data.get("result", data)
                if isinstance(result, dict):
                    fields = {k: type(v).__name__ for k, v in result.items()}
                    result = next((result[k] for k in ("profile", "data", "content", "pprof")
                                   if isinstance(result.get(k), str)), None)
                else:
                    fields = {"result": type(result).__name__}
                if not isinstance(result, str):
                    return {"captured": False, "http_status": 200, "response_fields": fields,
                            "content_type": content_type, "problem": "no profile bytes in JSON envelope"}
                body = base64.b64decode(result, validate=True)
                encoding = "base64 JSON"
            packed = body if body.startswith(b"\x1f\x8b") else gzip.compress(body, mtime=0)
            candidate = scratch / "capture.pprof.gz"
            candidate.write_bytes(packed)
            decoded = subprocess.run(["go", "tool", "pprof", "-top", "-nodecount=12", str(candidate)],
                                     cwd=scratch, env=env, capture_output=True, text=True, timeout=30)
            if decoded.returncode:
                return {"captured": False, "http_status": 200, "problem": "pprof could not decode response",
                        "content_type": content_type, "payload_bytes": len(body), "wire_encoding": encoding}
            output.write_bytes(packed)
            return {"captured": True, "http_status": 200, "sha256": digest(output),
                    "bytes": len(packed), "pprof_top": decoded.stdout.strip(), "file": output.name,
                    "wire_encoding": encoding, "content_type": content_type}
        finally:
            conn.close()

    expected = oracle(payload)

    def traffic():
        count = 0
        unavailable = Counter()
        while time.monotonic() < stop:
            reply = call("/scan/profile-load", "POST", payload, {"content-type": "application/octet-stream"})
            if reply["status"] in (404, 502, 503):
                unavailable[str(reply["status"])] += 1
            else:
                obs = expect_json(reply, 200)
                require((obs["variant"], obs["version"], obs["matches"], obs["bytes"])
                        == ("js", version, expected, len(payload)), "profile workload identity mismatch")
                count += 1
            time.sleep(.08)
        return count, unavailable

    with ThreadPoolExecutor(max_workers=5) as pool:
        stop = time.monotonic() + warm_seconds + 15
        generators = [pool.submit(traffic) for _ in range(4)]
        time.sleep(warm_seconds)
        profile = pool.submit(capture).result()
        traffic_counts = [task.result() for task in generators]
        profile["validated_requests"] = sum(n for n, _ in traffic_counts)
        profile["unavailable_responses"] = dict(sum((errors for _, errors in traffic_counts), Counter()))
        require(profile["validated_requests"] > 0, "no valid workload requests reached JS during profile load")
    return dict(profile, version=version, selector=selector, warm_seconds=warm_seconds, duration_ms=10000, separate_from_timed_samples=True)


def hosted(root, binary, env, target, approved, previous, receipt):
    validate_target(target, approved)
    require(target.get("probe_transport") == "remote-service-binding", "requires dedicated private staging")
    UUID(previous)
    require(not receipt.exists(), "choose an unused receipt path")
    protocol, local = read_json(PROTOCOL), read_json(root / "preflight.json")
    payloads = workloads(protocol)
    require(digest(PROTOCOL) == local["protocol_sha256"], "protocol changed after preflight")
    env = dict(env, CLOUDFLARE_ACCOUNT_ID=target["account_id"])
    require(versions(binary, root, env) == {k: local["toolchain"][k] for k in ("wrangler", "workerd", "node")}, "Wrangler installation changed")
    rec = {"schema": 1, "scenario": "hosted-four-language-hot-path", "started_at": timestamp(),
           "target_worker": approved, "transport": target["probe_transport"], "previous_version": previous,
           "protocol": protocol, "preflight": local, "versions": {}, "bundle_bytes": {}, "activations": [],
           "inter_request_pause_seconds": 1.15, "samples": [], "completed": False}

    def save():
        pending = receipt.with_suffix(".partial")
        write_json(pending, rec)
        pending.replace(receipt)

    with tempfile.TemporaryDirectory(prefix="wbench-", dir="/private/tmp" if Path("/private/tmp").exists() else None) as temp:
        scratch = Path(temp)
        configs = {}
        for lang in LANGS:
            dist = root / lang / "dist"
            require(files(dist) == local["packages"][lang]["hashes"] and digest(dist / "wrangler.json") == local["packages"][lang]["config_hash"], f"{lang} changed after preflight")
            # Upload only the module files that local workerd exercised.
            deploy = scratch / lang
            deploy.mkdir()
            for name in files(dist):
                shutil.copyfile(dist / name, deploy / name)
            config = read_json(dist / "wrangler.json")
            config.update(name=approved, account_id=target["account_id"], observability={"enabled": True})
            configs[lang] = deploy / "wrangler.json"
            write_json(configs[lang], config)

        def cli(args, lang="js", extra=None):
            cfg_path = configs[lang]
            return check([binary, *args, "--config", str(cfg_path)], cfg_path.parent, dict(env, **(extra or {})))

        def status():
            return active(json.loads(cli(["deployments", "status", "--json"])))

        require(status() == previous, "active version differs from the approved recovery point")
        with staging_client(target, binary, scratch, env) as call:
            before = expect_json(call("/version"), 200)
            require(before.get("release") == "A" and before.get("wasm_sha256"), "baseline is not D1 rehearsal A")
            row = read_json(receipt("wasm-deploy", "worker-p0/staging-provision.json"))["final_readback"]["d1_record"]
            record_path = "/records/" + row["key"]
            saved_value = expect_json(call(record_path), 200)
            require(saved_value == {"value": row["value"]}, "staging D1 recovery probe differs")
            rec["baseline"] = {"release": before, "d1_record": saved_value}
            save()
            last = previous

            def switch(lang):
                nonlocal last
                identifier = rec["versions"][lang]
                require(status() == last, "staging traffic changed independently")
                cli(["versions", "deploy", identifier + "@100", "--yes", "--message", "Four-language staging benchmark"])
                last = identifier
                require(status() == identifier, "version deployment not at 100%")
                for _ in range(45):
                    res = call("/which")
                    if res["status"] == 200 and json.loads(res["body"]) == {"variant": lang, "version": identifier}:
                        break
                    time.sleep(1)
                else:
                    raise RuntimeError(f"private staging did not serve {lang}")
                rec["activations"].append({"variant": lang, "version": identifier, "at": timestamp()})
                save()

            try:
                for lang in LANGS:
                    out = scratch / (lang + ".jsonl")
                    cli(["versions", "upload", "--message", "Four-language staging benchmark " + lang], lang,
                        {"WRANGLER_OUTPUT_FILE_PATH": str(out)})
                    rows = [json.loads(line) for line in out.read_text().splitlines()]
                    uploads = [r for r in rows if r.get("type") == "version-upload" and r.get("worker_name") == approved]
                    require(len(uploads) == 1, "ambiguous upload receipt")
                    rec["versions"][lang] = str(UUID(uploads[0]["version_id"]))
                    rec["bundle_bytes"][lang] = uploads[0]["bundle_size"]
                    save()
                log = scratch / "tail.json"
                with log.open("w") as stream, (scratch / "tail.stderr").open("w") as err, worker(
                    [binary, "tail", "--config", str(configs["js"]), "--format", "json"], scratch, env, stream, stderr=err
                ) as proc:
                    for index, order in enumerate(protocol["order"]):
                        for lang in order:
                            switch(lang)
                            await_tail(proc, log, call, last)
                            rows = measure_block(call, lang, last, index, protocol, payloads)
                            rec["samples"].extend(rows)
                            save()
                            missing = correlate(log, rows, last)
                            if missing:
                                rec.setdefault("missing_tail_labels", []).extend(missing)
                            save()
                            print(f"block {index + 1}: {lang} outputs verified, {len(rows) - len(missing)}/{len(rows)} CPU traces", flush=True)
                if not rec.get("missing_tail_labels"):
                    rec.update(decide(protocol, rec["samples"], rec["bundle_bytes"]))
                    save()
                switch("js")
                rec["cpu_profile"] = profile_js(call, last, target, binary, scratch, env, payloads["large"],
                                               receipt.with_suffix(".pprof.gz"))
            except BaseException as exc:
                rec["error"] = str(exc)[:1200]
                raise
            finally:
                save()
                live = status()
                if live != previous:
                    require(live in rec["versions"].values(), "staging has unrelated traffic; manual recovery required")
                    cli(["rollback", previous, "--yes", "--message", "Restore dedicated D1 staging after benchmark"])
                require(status() == previous, "previous version was not restored")
                for _ in range(45):
                    reply = call("/version")
                    if reply["status"] == 200 and json.loads(reply["body"]) == before:
                        break
                    time.sleep(1)
                else:
                    raise RuntimeError("original Worker did not resume serving")
                record = expect_json(call(record_path), 200)
                require(record == saved_value, "original D1 record differs after restoration")
                rec["restored"] = {"version": previous, "traffic_percent": 100, "identity": before,
                                   "d1_record": record, "at": timestamp()}
                rec["completed"] = "decision" in rec and "error" not in rec
                save()
            require(rec["completed"], "benchmark evidence incomplete; inspect the restored run journal")


def retry_profile(receipt, target, approved, binary, env):
    """Retry a missing stack capture on the recorded JS version, using no timed traffic."""
    validate_target(target, approved)
    rec = read_json(receipt)
    require(rec["target_worker"] == approved and rec["completed"] and not rec["cpu_profile"]["captured"],
            "needs a restored benchmark with a missing profile")
    require(rec["preflight"]["protocol_sha256"] == digest(PROTOCOL), "protocol differs")
    previous, version = rec["restored"]["version"], rec["versions"]["js"]
    env = dict(env, CLOUDFLARE_ACCOUNT_ID=target["account_id"])
    with tempfile.TemporaryDirectory(prefix="wprof-") as temp:
        scratch = Path(temp)
        config = scratch / "wrangler.json"
        write_json(config, {"name": approved, "account_id": target["account_id"], "compatibility_date": DATE})
        def cli(args):
            return check([binary, *args, "--config", str(config)], scratch, env)
        def status():
            return active(json.loads(cli(["deployments", "status", "--json"])))
        def save():
            pending = receipt.with_suffix(".partial")
            write_json(pending, rec)
            pending.replace(receipt)
        require(status() == previous, "staging has changed since restoration")
        with staging_client(target, binary, scratch, env) as call:
            identity = rec["restored"]["identity"]
            require(expect_json(call("/version"), 200) == identity, "recovery release mismatch")
            if "profile_attempts" not in rec:
                rec["profile_attempts"] = [rec["cpu_profile"]]
            save()
            try:
                cli(["versions", "deploy", version + "@100", "--yes", "--message", "Retry isolated staging CPU capture"])
                require(status() == version, "JS baseline is not at 100%")
                for _ in range(45):
                    reply = call("/which")
                    if reply["status"] == 200 and json.loads(reply["body"]) == {"variant": "js", "version": version}:
                        break
                    time.sleep(1)
                else:
                    raise RuntimeError("JS version did not serve the profiling path")
                for selector in (version, "latest-deployed"):
                    result = profile_js(call, version, target, binary, scratch, env,
                                        workloads(rec["protocol"])["large"], receipt.with_suffix(".pprof.gz"),
                                        warm_seconds=25, selector=selector)
                    rec["cpu_profile"] = result
                    rec["profile_attempts"].append(result)
                    save()
                    if result["captured"] or result["http_status"] != 404:
                        break
            finally:
                live = status()
                require(live in (previous, version), "independent staging deployment; manual recovery required")
                if live == version:
                    cli(["rollback", previous, "--yes", "--message", "Restore staging after CPU capture"])
                require(status() == previous, "profiling rollback failed")
                for _ in range(45):
                    reply = call("/version")
                    if reply["status"] == 200 and json.loads(reply["body"]) == identity:
                        break
                    time.sleep(1)
                else:
                    raise RuntimeError("recovery release did not serve its identity")
                row = read_json(receipt("wasm-deploy", "worker-p0/staging-provision.json"))["final_readback"]["d1_record"]
                record = expect_json(call("/records/" + row["key"]), 200)
                require(record == rec["baseline"]["d1_record"], "D1 readback mismatch")
                rec["profile_restored"] = {"version": previous, "traffic_percent": 100, "at": timestamp(),
                                           "identity": identity, "d1_record": record}
                save()


def verify(receipt):
    rec = read_json(receipt)
    protocol = read_json(PROTOCOL)
    require(rec["completed"] and rec["protocol"] == protocol and rec["preflight"]["protocol_sha256"] == digest(PROTOCOL),
            "incomplete receipt or protocol mismatch")
    require(rec["restored"]["version"] == rec["previous_version"] and rec["restored"]["traffic_percent"] == 100
            and rec["restored"]["identity"] == rec["baseline"]["release"]
            and rec["restored"]["d1_record"] == rec["baseline"]["d1_record"], "unverified recovery")
    order = [k for block in protocol["order"] for k in block]
    require([row["variant"] for row in rec["activations"]] == [*order, "js"], "activation order changed")
    for row in rec["activations"]:
        require(rec["versions"][row["variant"]] == row["version"], "activation identity mismatch")
    payloads = workloads(protocol)
    for k, data in payloads.items():
        require(rec["preflight"]["payloads"][k] == {"sha256": sha256(data).hexdigest(),
                "bytes": len(data), "matches": oracle(data)}, "input identity mismatch")
    rows = rec["samples"]
    count = len(order) * (1 + 2 * protocol["samples_per_size_per_block"])
    require(len({r["request_id"] for r in rows}) == len(rows) == count, "duplicate or missing sample")
    for r in rows:
        expected = rec["preflight"]["payloads"][r["size"]]
        require(r["version"] == rec["versions"][r["variant"]] and r["bytes"] == expected["bytes"]
                and r["matches"] == expected["matches"] and r["cpu_ms"] >= 0 and r["latency_ms"] > 0,
                "invalid response, timing or version")
        trace = r["trace"]
        require((trace["trial"], trace["version"], trace["cpu_ms"], trace["outcome"])
                == (r["request_id"], r["version"], r["cpu_ms"], "ok") and trace["timestamp_ms"] > 0,
                "stored CPU trace mismatch")
    for key, value in decide(protocol, rows, rec["bundle_bytes"]).items():
        require(rec[key] == value, "cannot reproduce " + key)
    profile = rec["cpu_profile"]
    require(profile["version"] == rec["versions"]["js"] and profile["separate_from_timed_samples"], "profile identity mismatch")
    if profile["captured"]:
        profile_path = receipt.parent / profile["file"]
        require(profile["http_status"] == 200 and profile["validated_requests"] > 0
                and digest(profile_path) == profile["sha256"] and profile_path.stat().st_size == profile["bytes"],
                "profile capture mismatch")
    if "profile_attempts" in rec:
        recovery = rec["profile_restored"]
        require(recovery["version"] == rec["previous_version"] and recovery["traffic_percent"] == 100
                and recovery["identity"] == rec["baseline"]["release"]
                and recovery["d1_record"] == rec["baseline"]["d1_record"], "profiling recovery mismatch")
    print(f"{len(rows)} samples verified; {rec['decision']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    modes.add_parser("prepare").add_argument("packages", type=Path)
    modes.add_parser("verify").add_argument("receipt", type=Path)
    retry = modes.add_parser("retry-profile")
    retry.add_argument("receipt", type=Path)
    retry.add_argument("--target", type=Path, required=True)
    retry.add_argument("--approve-worker", required=True)
    run = modes.add_parser("hosted")
    run.add_argument("packages", type=Path)
    run.add_argument("--target", type=Path, required=True)
    run.add_argument("--approve-worker", required=True)
    run.add_argument("--expected-version", required=True)
    run.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args()
    if args.mode == "verify":
        verify(args.receipt)
        return
    env = dict(os.environ, WRANGLER_SEND_METRICS="false", CI="1")
    binary = wrangler("rust-worker-d1", env, False)
    if args.mode == "retry-profile":
        retry_profile(args.receipt.resolve(), read_json(args.target), args.approve_worker, binary, env)
    elif args.mode == "prepare":
        prepare(args.packages.resolve(), binary, env)
    else:
        hosted(args.packages.resolve(), binary, env, read_json(args.target), args.approve_worker,
               args.expected_version, args.receipt.resolve())


if __name__ == "__main__":
    main()
