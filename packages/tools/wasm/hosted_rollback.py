"""Cloudflare staging adapter for staging_rollback.py. Importing it performs no I/O."""
from contextlib import contextmanager
from functools import partial
from http.client import HTTPConnection, HTTPSConnection
from pathlib import Path
import socket
import json
import os
import re
import tempfile
import time
from uuid import UUID, uuid4

from subprocess import DEVNULL

from examples import check, worker
from sources import read_json, write_json
from staging_rollback import (MARKER, config, correlate, data_phase, dry_run_payload, file_hashes, migrate,
                              migrations, now, retained_row, sql)
from worker_scenarios import digest, require, versions


def validate_target(target, approved):
    for field in ("worker", "database"):
        require(re.fullmatch(r"[a-z0-9-]{1,55}-staging", target[field]), f"expected dedicated {field} ending in -staging")
    require(approved == target["worker"], "approval must name the exact staging Worker")
    require(re.fullmatch("[0-9a-f]{32}", target["account_id"]), "invalid account ID")
    for field in ("database_id", "previous_version"):
        require(str(UUID(target[field])) == target[field], f"invalid {field}")
    transport = target.get("probe_transport", "https")
    require(transport in ("https", "remote-service-binding"), "unknown staging probe transport")
    if transport == "https":
        require(re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", target["hostname"]), "supply a bare protected hostname")


def validate_inputs(root, receipt, binary, env):
    require(receipt["passed"] and receipt["scenario"] == "staging-rollback-local", "local preflight missing")
    require(versions(binary, root, env)["wrangler"] == receipt["toolchain"]["wrangler"], "Wrangler version changed")
    for label in ("A", "B"):
        files = file_hashes(root / label)
        require(files == receipt["inputs"][label], f"{label} inputs changed after preflight")
        expected = {"migrations/" + p.name: digest(p) for p in migrations(label)}
        actual = {k: v for k,v in files.items() if k.startswith("migrations/")}
        approved = {"migrations/0001_records.sql": "1af4d44d26af4c8b76f77ca8865cf04fdb8e3da324b96e90fe5f04827f187834"}
        if label == "B":
            approved["migrations/0002_record_writer.sql"] = "36b3f394f981c650e80bf4d68420b4a1eea59a768c2fc817ed4599071f5b2875"
        require(actual == expected == approved, f"{label} requires a migration recovery review")


def active(deployment):
    rows = deployment["versions"]
    require(len(rows) == 1 and rows[0]["percentage"] == 100, "expected a single version at 100%")
    return rows[0]["version_id"]


def safe_call(host, path, method="GET", body=None, headers=None):
    # No redirects. Access credentials are sent only to the operator-approved hostname.
    headers = dict(headers or {})
    for name in ("CF-Access-Client-Id", "CF-Access-Client-Secret"):
        value = os.getenv(name.upper().replace("-", "_"))
        if value:
            headers[name] = value
    conn = HTTPSConnection(host, timeout=10)
    try:
        conn.request(method, path, body, headers)
        res = conn.getresponse()
        return {"status": res.status, "body": res.read(65536).decode()}
    finally:
        conn.close()


@contextmanager
def staging_client(target, binary, scratch, env):
    if target.get("probe_transport", "https") == "https":
        yield partial(safe_call, target["hostname"])
        return
    cfg = scratch / "probe.json"
    write_json(cfg, {"name": target["worker"] + "-probe", "account_id": target["account_id"],
                     "compatibility_date": "2026-12-01", "services": [
                         {"binding": "STAGING", "service": target["worker"], "remote": True}]})
    sock = scratch / "probe.sock"
    pkg = Path(binary).absolute().parent.parent / "wrangler"
    args = ["node", str(Path(__file__).with_name("private_staging_probe.cjs").resolve()),
            str(pkg), str(cfg), str(sock), target["worker"]]
    with (scratch / "binding.log").open("w+") as log, worker(args, scratch, env, log) as proc:
        deadline = time.monotonic() + 90
        while not sock.exists():
            if proc.poll() is not None or time.monotonic() > deadline:
                log.seek(0)
                raise RuntimeError("private staging binding did not start: " + log.read()[-900:])
            time.sleep(.2)

        def call(path, method="GET", body=None, headers=None):
            conn = HTTPConnection("localhost", timeout=20)
            try:
                conn.sock = socket.socket(socket.AF_UNIX)
                conn.sock.settimeout(20)
                conn.sock.connect(str(sock))
                conn.request(method, path, body, headers or {})
                res = conn.getresponse()
                return {"status": res.status, "body": res.read(65536).decode()}
            finally:
                conn.close()
        yield call


def await_identity(call, label, sha):
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        reply = call("/version")
        if reply["status"] == 200 and json.loads(reply["body"]) == {"release": label, "wasm_sha256": sha}:
            return
        time.sleep(2)
    raise RuntimeError(f"hostname did not serve the approved {label} digest")


def tail_entries(text):
    # Wrangler 4.170.0 writes a stream of indented JSON objects.
    decoder = json.JSONDecoder()
    remaining = text.lstrip()
    while remaining:
        try:
            trace, end = decoder.raw_decode(remaining)
        except json.JSONDecodeError:
            return None  # A partially flushed final event is retried.
        yield trace
        remaining = remaining[end:].lstrip()


def tail_event(text, request_id):
    for trace in tail_entries(text):
        for item in trace.get("logs", []):
            for msg in item.get("message", []):
                if isinstance(msg, str) and MARKER in msg:
                    event = json.loads(msg.split(MARKER, 1)[1])
                    if event.get("request_id") == request_id:
                        return event


def wait_for_tail(proc, path, call, key):
    # Establish the live subscription with a harmless probe before the one failing request.
    route = "/health?tail=" + key
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        require(proc.poll() is None, "Wrangler tail exited before the readiness probe")
        require(call(route)["status"] == 200, "staging readiness probe failed")
        for trace in tail_entries(path.read_text()):
            url = (trace.get("event") or {}).get("request", {}).get("url", "")
            if url.endswith(route):
                return
        time.sleep(2)
    raise RuntimeError("no candidate-version tail stream observed the staging readiness probe")


@contextmanager
def trace_candidate(binary, cfg, version, scratch, env):
    path = scratch / "candidate-tail.json"
    # Keep stderr banners out of the JSON stream; use the worker helper for process group cleanup.
    with path.open("w") as stream, worker([binary, "tail", "--config", str(cfg), "--format", "json",
                                           "--version-id", version], scratch, env, stream, stderr=DEVNULL) as proc:
        yield proc, path


def trace_failure(proc, path, obs):
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        require(proc.poll() is None, "Wrangler tail exited before the incident was observed")
        event = tail_event(path.read_text(), obs["request_id"])
        if event:
            return correlate(event, obs)
        time.sleep(2)
    raise RuntimeError("no version-filtered tail event matched the candidate request")


def run_sequence(previous, upload, switch, rollback, status, probe, migration, save):
    journal = {"previous_version": previous, "versions": {}, "steps": [], "passed": False}
    ids = journal["versions"]
    fallback = previous

    def observed(expected, propagating_from=None):
        deployment = status()
        deadline = time.monotonic() + 30
        while propagating_from and active(deployment) == propagating_from and time.monotonic() < deadline:
            time.sleep(1)
            deployment = status()
        require(active(deployment) == expected, "traffic changed outside the rehearsal; inspect staging")
        return {"deployment_id": deployment["id"], "version_id": expected, "percentage": 100}

    try:
        observed(previous)
        for label in ("A", "B"):
            before = fallback
            observed(before)
            migration(label)
            ids[label] = upload(label)
            require(ids[label] != previous and len(set(ids.values())) == len(ids), "expected distinct new version IDs")
            save(journal)
            observed(before)
            switch(ids[label])
            traffic = observed(ids[label], before)
            journal["steps"].append({**traffic, **probe(label, "initial" if label == "A" else "candidate")})
            if label == "A":
                fallback = ids["A"]
            save(journal)
        observed(ids["B"])
        rollback(ids["A"])
        traffic = observed(ids["A"], ids["B"])
        journal["steps"].append({**traffic, **probe("A", "restored")})
        journal["passed"] = True
    finally:
        # A lost CLI response can hide a successful switch. Recover by observing live state.
        save(journal)
        if not journal["passed"] and ids:
            current = active(status())
            if current in ids.values() and current != fallback:
                rollback(fallback)
                journal["recovery"] = observed(fallback, current)
            else:
                journal["active_on_failure"] = current
        save(journal)


def rehearse(root, target, approved, receipt, binary, env):
    validate_target(target, approved)
    local = read_json(root / "preflight.json")
    validate_inputs(root, local, binary, env)
    require(not receipt.exists(), "choose a new hosted receipt path")
    key = uuid4().hex[:20]
    env = dict(env, CLOUDFLARE_ACCOUNT_ID=target["account_id"])
    with tempfile.TemporaryDirectory(prefix="wasm-hosted-rollback-") as temp:
        scratch = Path(temp)
        cfgs = {}
        for label in ("A", "B"):
            cfg = scratch / (label + ".json")
            write_json(cfg, config(root, label, target))
            payload = dry_run_payload(binary, scratch, cfg, label, env)
            require(payload == local["dry_run_payloads"][label], f"{label} differs from the local dry run")
            cfgs[label] = cfg

        def cli(args, label="A", extra=None):
            return check([binary, *args, "--config", str(cfgs[label])], scratch, dict(env, **(extra or {})))

        def status():
            return json.loads(cli(["deployments", "status", "--json"]))

        uploaded_settings = {}

        def upload(label):
            path = scratch / (label + ".jsonl")
            cli(["versions", "upload", "--message", "D1 rollback rehearsal " + label], label,
                {"WRANGLER_OUTPUT_FILE_PATH": str(path)})
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            hits = [row for row in rows if row["type"] == "version-upload" and row["worker_name"] == approved]
            require(len(hits) == 1, "missing unambiguous Worker version upload receipt")
            identifier = str(UUID(hits[0]["version_id"]))
            version = json.loads(cli(["versions", "view", identifier, "--json"], label))
            resources = version["resources"]
            bindings = [b for b in resources["bindings"] if b["type"] == "d1"]
            require(len(bindings) == 1 and bindings[0]["name"] == "DB"
                    and bindings[0].get("id", bindings[0].get("database_id")) == target["database_id"],
                    "uploaded version has a different D1 binding")
            runtime = resources["script_runtime"]
            require(version["id"] == identifier and runtime["compatibility_date"] == local["compatibility_date"]
                    and (runtime.get("compatibility_flags") or []) == local["compatibility_flags"],
                    "uploaded version runtime differs from preflight")
            uploaded_settings[label] = {"version_id": identifier, "binding": "DB", "database_id": target["database_id"],
                                        "compatibility_date": runtime["compatibility_date"],
                                        "compatibility_flags": runtime.get("compatibility_flags") or []}
            return identifier

        def switch(identifier):
            cli(["versions", "deploy", identifier + "@100", "--yes", "--message", "D1 staging rehearsal"])

        def rollback(identifier):
            cli(["rollback", identifier, "--yes", "--message", "Restore D1 staging rehearsal baseline"])

        def probe(label, step):
            sha = local["inputs"][label]["index_bg.wasm"]
            await_identity(call, label, sha)
            if label == "B":
                with trace_candidate(binary, cfgs[label], ids[label], scratch, env) as (proc, path):
                    wait_for_tail(proc, path, call, key)
                    obs = data_phase(call, label, step, key, sha)
                    obs["tail_event"] = trace_failure(proc, path, obs)
            else:
                obs = data_phase(call, label, step, key, sha)
            if step == "restored":
                obs["d1_after_rollback"] = retained_row(binary, cfgs[label], ["--remote"], key, env)
            return obs

        def migration(label):
            migrate(binary, cfgs[label], ["--remote"], env)

        ids = {}
        def save(journal):
            ids.update(journal["versions"])
            pending = receipt.with_suffix(receipt.suffix + ".partial")
            write_json(pending, {"schema": 1, "scenario": "hosted-staging-rollback", "recorded_at": now(),
                                 "target": target, "binding": "DB", "inputs": local["inputs"],
                                 "local_build_toolchain": local["toolchain"], "uploaded_settings": uploaded_settings,
                                 "compatibility_date": local["compatibility_date"],
                                 "compatibility_flags": local["compatibility_flags"], **journal})
            pending.replace(receipt)

        db = json.loads(cli(["d1", "info", "DB", "--json"]))
        require((db["uuid"], db["name"]) == (target["database_id"], target["database"]), "D1 binding mismatch")
        tables = sql(binary, cfgs["A"], ["--remote"],
                     "SELECT name FROM sqlite_schema WHERE type='table' AND name NOT GLOB 'sqlite_*' "
                     "AND name NOT GLOB '_cf_*'", env)
        require(not tables, "staging D1 must be empty; inspect recovery point before retrying")
        with staging_client(target, binary, scratch, env) as call:
            run_sequence(target["previous_version"], upload, switch, rollback, status, probe, migration, save)
