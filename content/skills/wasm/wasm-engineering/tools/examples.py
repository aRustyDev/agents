"""Run the pinned local Workers smoke checks and standalone example scenarios."""
import argparse
from contextlib import contextmanager
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import platform
import shutil
import signal
import socket
import subprocess
import tempfile
import time

from sources import ROOT, read_json, write_json

WORKERS = {"go": ("go",), "tinygo": ("tinygo", "wasm-opt"),
           "rust-module": ("cargo", "wasm-bindgen"), "rust-worker": ("cargo", "worker-build")}


@contextmanager
def worker(command, directory, env, log, *, stderr=None):
    process = subprocess.Popen(command, cwd=directory, env=env, stdout=log, stderr=log if stderr is None else stderr,
                               start_new_session=True)
    try:
        yield process
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()


def request(port, path="/", method="GET", body=None, headers=None):
    conn = HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        conn.request(method, path, body, headers or {})
        response = conn.getresponse()
        return {"status": response.status, "body": response.read().decode("utf-8")}
    finally:
        conn.close()


def check(command, directory, env):
    result = subprocess.run(command, cwd=directory, env=env, text=True, check=False,
                            capture_output=True, timeout=300)
    if result.returncode:
        raise RuntimeError(f"{' '.join(command)} failed: {result.stderr.strip()} {result.stdout.strip()}")
    return result.stdout.strip()


def smoke(name, install):
    directory = ROOT / "examples" / name
    missing = [cmd for cmd in ("npm", "node", *WORKERS[name]) if not shutil.which(cmd)]
    if missing:
        raise RuntimeError(f"{name} needs {', '.join(missing)}")
    with tempfile.TemporaryDirectory(prefix="wasm-smoke-") as temp:
        temp = Path(temp)
        env = dict(os.environ, WRANGLER_SEND_METRICS="false", WRANGLER_LOG_PATH=str(temp / "wrangler.log"))
        if install:
            check(["npm", "ci"], directory, env)
        if not (directory / "node_modules/.bin/wrangler").exists():
            raise RuntimeError(f"{name}: run npm ci or pass --install")
        check(["npm", "run", "build"], directory, env)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        dev = ["npm", "run", "dev", "--", "--ip", "127.0.0.1", "--port", str(port)]
        with (temp / "server.log").open("w+") as log, worker(dev, directory, env, log) as process:
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline and process.poll() is None:
                try:
                    first = request(port)
                except OSError:
                    time.sleep(.2)
                    continue
                responses = [first, request(port), request(port)]
                if all(response == {"status": 200, "body": "42"} for response in responses):
                    break
                raise RuntimeError(f"{name}: HTTP assertion failed: {responses}")
            else:
                log.seek(0)
                raise RuntimeError(f"{name} did not start: {log.read()}")
        config = read_json(directory / "wrangler.jsonc")
        lock = read_json(directory / "package-lock.json")["packages"]
        return {"schema": 1, "scenario": name, "host": "local workerd",
                "platform": platform.platform(), "node": check(["node", "--version"], directory, env),
                "wrangler": lock["node_modules/wrangler"]["version"],
                "workerd": lock["node_modules/workerd"]["version"],
                "compatibility_date": config["compatibility_date"], "checks": responses}


def failure(output, name, exc):
    write_json(output / f"{name}.json", {"schema": 1, "scenario": name, "passed": False, "error": str(exc)})
    print(f"{name}: {exc}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=[*WORKERS, "workers", "diagnose", "benchmark"])
    parser.add_argument("output", type=Path)
    parser.add_argument("--install", action="store_true", help="install pinned npm dependencies with npm ci")
    parser.add_argument("--wasm-tools", default=os.getenv("WASM_TOOLS", "wasm-tools"))
    parser.add_argument("--wasm-opt", default=os.getenv("WASM_OPT", "wasm-opt"))
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    if args.scenario in {"diagnose", "benchmark"}:
        name = args.scenario
        directory = ROOT / "examples" / name
        env = dict(os.environ, WASM_TOOLS=args.wasm_tools, WASM_OPT=args.wasm_opt)
        receipt = output / f"{name}.json"
        try:
            if name == "diagnose":
                write_json(receipt, json.loads(check(["node", "run.mjs"], directory, env)))
            else:
                if args.install:
                    check(["npm", "ci"], directory, env)
                check(["npm", "run", "benchmark", "--", "--wasm-tools", args.wasm_tools,
                       "--wasm-opt", args.wasm_opt, "--output", str(receipt)], directory, env)
        except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
            failure(output, name, exc)
            return 1
        return 0
    names = tuple(WORKERS) if args.scenario == "workers" else (args.scenario,)
    passed = True
    for name in names:
        try:
            write_json(output / f"{name}.json", smoke(name, args.install))
        except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
            failure(output, name, exc)
            passed = False
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
