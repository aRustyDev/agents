import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time


FIXTURE_FILES = (
    "README.md", "baseline.json", "proposed.json", "negative-control.json",
    "package.json", "package-lock.json", "worker.mjs", "unit.wasm",
)
WRANGLER = "./node_modules/.bin/wrangler"


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def response(port, path):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request("GET", path)
        result = connection.getresponse()
        return {"status": result.status, "body": result.read().decode("utf-8"),
                "content_type": result.getheader("Content-Type")}
    finally:
        connection.close()


def assert_responses(expected, actual):
    mismatches = []
    for path, checks in expected.items():
        for field, value in checks.items():
            observed = actual.get(path, {}).get(field)
            if observed != value:
                mismatches.append({"method": "GET", "path": path, "field": field,
                                   "expected": value, "actual": observed})
    return mismatches


def collect_hashes(root, paths):
    return {str(path.relative_to(root)): sha256(path) for path in sorted(paths)}


def run(config_name, expected):
    source = Path.cwd()
    with tempfile.TemporaryDirectory(prefix="wasm-row-", dir="/tmp") as temp:
        root = Path(temp)
        for name in FIXTURE_FILES:
            shutil.copy2(source / name, root / name)
        (root / "node_modules").symlink_to(source / "node_modules", target_is_directory=True)
        env_overrides = {
            "WRANGLER_SEND_METRICS": "false", "FORCE_COLOR": "0", "CI": "true",
            "XDG_CONFIG_HOME": str(root / "xdg-config"),
            "XDG_CACHE_HOME": str(root / "xdg-cache"),
            "XDG_STATE_HOME": str(root / "xdg-state"),
            "WRANGLER_LOG_PATH": str(root / "wrangler-debug.log"),
        }
        env = {**os.environ, **env_overrides}
        bundle_cmd = [WRANGLER, "deploy", "--dry-run", "--config", config_name, "--outdir", "bundle"]
        dev_cmd = [WRANGLER, "dev", "--local", "--config", config_name, "--ip", "127.0.0.1",
                   "--port", "0", "--inspector-port", "0", "--persist-to", "state",
                   "--show-interactive-dev-session=false"]
        result = {
            "config_file": config_name, "configuration": json.loads((root / config_name).read_text()),
            "expectations": expected, "actual_responses": {},
            "sha256": collect_hashes(root, [root / name for name in FIXTURE_FILES]),
            "private_working_directory": str(root), "environment_overrides": env_overrides,
            "commands": {"bundle_argv": bundle_cmd, "dev_argv": dev_cmd},
        }
        bundle = subprocess.run(bundle_cmd, cwd=root, env=env, capture_output=True, text=True, timeout=25)
        hashes = collect_hashes(root, (p for p in (root / "bundle").rglob("*") if p.is_file()))
        result["bundle"] = {"exit_code": bundle.returncode, "stdout": bundle.stdout, "stderr": bundle.stderr,
                            "sha256": hashes}
        stdout = root / "dev.stdout"
        stderr = root / "dev.stderr"
        port = None
        startup_error = None
        with stdout.open("wb") as out, stderr.open("wb") as err:
            proc = subprocess.Popen(dev_cmd, cwd=root, env=env, stdin=subprocess.DEVNULL,
                                    stdout=out, stderr=err, start_new_session=True)
            try:
                deadline = time.monotonic() + 20
                while time.monotonic() < deadline and proc.poll() is None:
                    match = re.search(r"Ready on http://127\.0\.0\.1:(\d+)", stdout.read_text())
                    if match:
                        port = int(match[1])
                        break
                    time.sleep(0.08)
                if port is None:
                    raise RuntimeError("Wrangler exited or did not publish a loopback ready URL")
                for path in expected:
                    result["actual_responses"][path] = response(port, path)
                result["live_dev_wasm_sha256"] = collect_hashes(root, (root / ".wrangler").rglob("*.wasm"))
            except (OSError, RuntimeError, http.client.HTTPException) as error:
                startup_error = str(error)
            finally:
                if proc.poll() is None:
                    os.killpg(proc.pid, signal.SIGTERM)
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        os.killpg(proc.pid, signal.SIGKILL)
                        proc.wait(timeout=5)
        listener_closed = None
        if port is not None:
            with socket.socket() as sock:
                sock.settimeout(0.5)
                listener_closed = sock.connect_ex(("127.0.0.1", port)) != 0
        result["runtime"] = {
            "ready_url": f"http://127.0.0.1:{port}" if port is not None else None,
            "exit_code": proc.returncode if proc.returncode >= 0 else None,
            "exit_signal": signal.Signals(-proc.returncode).name if proc.returncode < 0 else None,
            "listener_closed": listener_closed, "error": startup_error,
            "stdout": stdout.read_text(), "stderr": stderr.read_text(),
        }
        input_hash = result["sha256"]["unit.wasm"]
        wasm_hashes = [digest for path, digest in hashes.items() if path.endswith(".wasm")]
        result["bundle"]["wasm_matches_input"] = wasm_hashes == [input_hash]
        js_present = any(path.endswith((".js", ".mjs")) for path in hashes)
        result["bundle"]["javascript_entrypoint_present"] = js_present
        result["mismatches"] = assert_responses(expected, result["actual_responses"])
        result["assertion_exit_code"] = int(bool(result["mismatches"] or startup_error or
                                                 not listener_closed or bundle.returncode or
                                                 not result["bundle"]["wasm_matches_input"] or not js_present))
        return result


if __name__ == "__main__":
    name, status_text, *exact_body = sys.argv[1:]
    expected = {"/health": {"status": 200, "body": "ready"}, "/": {"status": int(status_text)}}
    if exact_body:
        expected["/"]["body"] = exact_body[0]
    observed = run(name, expected)
    print(json.dumps(observed, indent=2))
    sys.exit(observed["assertion_exit_code"])
