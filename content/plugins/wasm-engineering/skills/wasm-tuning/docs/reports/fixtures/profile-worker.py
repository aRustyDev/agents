"""Run one Worker entry against the files named in workload.json and print raw observations."""
import argparse
import gzip
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import tempfile
import time

root = Path(__file__).resolve().parents[1]
worker = root / "worker-hot-path"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("entry", choices=("worker-js.ts", "worker-raw.ts", "worker-optimized.ts"))
args = parser.parse_args()
wrangler = worker / "node_modules/.bin/wrangler"
cfg = json.loads((root / "workload.json").read_text())
settings = cfg["sampling"]


def request(connection, payload):
    started = time.perf_counter_ns()
    connection.request("POST", "/", body=payload)
    response = connection.getresponse()
    data = json.loads(response.read())
    return {"ms": (time.perf_counter_ns() - started) / 1e6, "status": response.status, "result": data}


with tempfile.TemporaryDirectory(prefix="worker-bench-") as temp:
    log = Path(temp) / "console.log"
    env = dict(os.environ, CI="1", CLOUDFLARE_SEND_METRICS="false",
               XDG_CONFIG_HOME=str(Path(temp) / "xdg"), WRANGLER_LOG_PATH=str(Path(temp) / "debug.log"))
    samples = []
    for trial in range(settings["trials"]):
        with log.open("w") as stream:
            proc = subprocess.Popen(
                [str(wrangler), "dev", args.entry, "--local", "--ip", "127.0.0.1", "--port", "0",
                 "--inspector-port", "0"], cwd=worker, env=env, stdout=stream,
                stderr=subprocess.STDOUT, start_new_session=True,
            )
        try:
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline and proc.poll() is None:
                ready = re.search(r"Ready on http://127\.0\.0\.1:(\d+)", log.read_text())
                if ready:
                    break
                time.sleep(0.02)
            else:
                raise RuntimeError(log.read_text()[-3000:])
            connection = http.client.HTTPConnection("127.0.0.1", int(ready[1]), timeout=5)
            try:
                for case in cfg["inputs"]:
                    payload = (root / case["file"]).read_bytes()
                    oracle = {"matches": case["matches"], "bytes": case["bytes"]}
                    for phase, count in (("warmup", settings["warmup"]), ("warm", settings["samples"])):
                        for _ in range(count):
                            row = request(connection, payload)
                            if (row["status"], row["result"]) != (200, oracle):
                                raise ValueError(f"Oracle mismatch on {case['file']}: {row}")
                            if phase == "warm":
                                samples.append({"trial": trial + 1, "payload": case["file"], **row})
            finally:
                connection.close()
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait()
    out = Path(temp) / "bundle"
    pack = subprocess.run(
        [str(wrangler), "deploy", args.entry, "--dry-run", "--outdir", str(out)],
        cwd=worker, env=env, check=True, capture_output=True,
    )
    files = {}
    for path in sorted(out.iterdir()):
        if path.suffix in {".js", ".mjs", ".wasm"}:
            content = path.read_bytes()
            files[path.name] = {
                "bytes": len(content), "sha256": hashlib.sha256(content).hexdigest(),
                "gzip_bytes": len(gzip.compress(content, compresslevel=9, mtime=0)),
            }
    print(json.dumps({"entry": args.entry, "emitted_files": files, "samples": samples}, indent=2))
