"""Run paired loopback requests through one Worker and one TCP connection per trial."""

import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time


def checked_request(connection, payload, arm, matches):
    started = time.perf_counter_ns()
    connection.request("POST", "/", body=payload, headers={"x-scan-arm": arm})
    response = connection.getresponse()
    result = json.loads(response.read())
    elapsed_ms = (time.perf_counter_ns() - started) / 1e6
    echo = response.getheader("x-scan-arm")
    expected = {"matches": matches, "bytes": len(payload)}
    if (response.status, echo, result) != (200, arm, expected):
        raise RuntimeError(f"{arm}: expected HTTP 200 with {expected}, got {response.status}, {echo}, {result}")
    return {"ms": elapsed_ms, "status": response.status, "arm": echo, "result": result}


def ready_port(process, log):
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline and process.poll() is None:
        if match := re.search(r"Ready on http://127\.0\.0\.1:(\d+)", log.read_text(errors="replace")):
            return int(match[1])
        time.sleep(0.02)
    raise RuntimeError(f"Wrangler readiness failed:\n{log.read_text(errors='replace')[-4000:]}")


def stop(process):
    if process.poll() is None:
        os.killpg(process.pid, signal.SIGTERM)
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=5)


def run(plan_path):
    plan = json.loads(plan_path.read_text())
    project = plan_path.parent / "fixture"
    worker = project / "worker-hot-path"
    payload = (project / plan["payload"]["file"]).read_bytes()
    assert hashlib.sha256(payload).hexdigest() == plan["payload"]["sha256"]
    assert len(payload) == plan["payload"]["bytes"]
    assert sum(line.startswith(b"WARN ") for line in payload.split(b"\n")) == plan["payload"]["matches"]
    alternate = b"x" * len(payload)
    warm, controls = [], []
    for trial in range(1, plan["trials"] + 1):
        arms = ("scan", "noop") if trial % 2 else ("noop", "scan")
        log = project / f"wrangler-{trial}.log"
        env = dict(os.environ, CI="1", CLOUDFLARE_SEND_METRICS="false",
                   XDG_CONFIG_HOME=str(project / "xdg"),
                   WRANGLER_LOG_PATH=str(project / f"wrangler-{trial}-debug.log"))
        with log.open("w") as stream:
            process = subprocess.Popen(
                [str(worker / "node_modules/.bin/wrangler"), "dev", "worker-matched.ts",
                 "--local", "--ip", "127.0.0.1", "--port", "0", "--inspector-port", "0"],
                cwd=worker, env=env, stdout=stream, stderr=subprocess.STDOUT, start_new_session=True,
            )
        try:
            connection = http.client.HTTPConnection("127.0.0.1", ready_port(process, log), timeout=5)
            try:
                for phase, count in (("warmup", plan["warmup_pairs"]), ("warm", plan["timed_pairs"])):
                    for pair in range(1, count + 1):
                        for position, arm in enumerate(arms, start=1):
                            row = checked_request(connection, payload, arm, plan["payload"]["matches"])
                            if phase == "warm":
                                warm.append({"trial": trial, "pair": pair, "position": position, **row})
                for arm in arms:
                    expected = 0 if arm == "scan" else plan["payload"]["matches"]
                    controls.append({"trial": trial, **checked_request(connection, alternate, arm, expected)})
            finally:
                connection.close()
        finally:
            stop(process)
        print(f"Trial {trial}/{plan['trials']} completed", file=sys.stderr, flush=True)
    return {
        "schema_version": 1, "warm": warm, "same_size_controls": controls,
        "same_size_control_sha256": hashlib.sha256(alternate).hexdigest(),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=lambda path: Path(path).resolve(strict=True))
    args = parser.parse_args()
    print(json.dumps(run(args.plan), indent=2))
