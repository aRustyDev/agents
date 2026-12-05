"""Run local workerd acceptance checks for ABI, compatibility, and D1."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import re
import shutil
import socket
import subprocess
from tempfile import TemporaryDirectory
import time

from examples import check, failure, request, worker
from sources import ROOT, read_json, write_json

EXAMPLES = ROOT / "examples"
COMPAT_FIXTURES = {
    "rust-module": "generated/arithmetic_bg.wasm",
    "rust-worker": "build/index_bg.wasm",
}
SOURCE_FILES = ("Cargo.lock", "Cargo.toml", "package.json", "rust-toolchain.toml", "wrangler.jsonc")


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def wrangler(fixture, env, install):
    directory = EXAMPLES / fixture
    if install:
        check(["npm", "ci"], directory, env)
    binary = directory / "node_modules/.bin/wrangler"
    require(binary.is_file(), f"{fixture}: run npm ci or pass --install")
    return str(binary)


def versions(binary, directory, env):
    # Resolve workerd from the selected Wrangler installation, including its own
    # transitive dependency when multiple CLI versions are installed.
    package = Path(binary).parent.parent / "wrangler" / "package.json"
    script = """
    const {createRequire} = require("node:module");
    const fromWrangler = createRequire(process.argv[1]);
    console.log(JSON.stringify({
      wrangler: fromWrangler("./package.json").version,
      workerd: fromWrangler("workerd/package.json").version,
      node: process.version,
    }));
    """
    return json.loads(check(["node", "-e", script, str(package)], directory, env))


@contextmanager
def local_worker(binary, directory, env, log_path, *args, ready="/health", expected="ready"):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    command = [binary, "dev", "--local", "--ip", "127.0.0.1", "--port", str(port), *args]
    with log_path.open("w+") as log, worker(command, directory, env, log) as process:
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline and process.poll() is None:
            if ready is None:
                if f"Ready on http://127.0.0.1:{port}" in log_path.read_text(errors="replace"):
                    yield port
                    return
                time.sleep(.05)
                continue
            try:
                response = request(port, ready)
            except OSError:
                time.sleep(.2)
                continue
            if response == {"status": 200, "body": expected}:
                yield port
                return
            log.seek(0)
            raise RuntimeError(f"{directory.name}: unexpected readiness response {response}; {log.read()}")
        log.seek(0)
        raise RuntimeError(f"{directory.name}: local Worker did not start: {log.read()}")


def common(fixture, binary, env, artifact):
    directory = EXAMPLES / fixture
    config = read_json(directory / "wrangler.jsonc")
    return {
        "fixture": fixture, "artifact_type": artifact, "host": "local workerd",
        "platform": platform.platform(), "target": "wasm32-unknown-unknown",
        "compatibility_date": config["compatibility_date"],
        "compatibility_flags": config.get("compatibility_flags", []),
        "toolchain": {**versions(binary, directory, env),
                      "rustc": check(["rustc", "--version"], directory, env)},
    }


def expect_json(response, status):
    require(response["status"] == status, f"expected HTTP {status}, got {response}")
    return json.loads(response["body"])


def abi(scratch, env, install):
    name = "worker-abi"
    directory = EXAMPLES / name
    binary = wrangler(name, env, install)
    with local_worker(binary, directory, env, scratch / "worker.log") as port:
        def transform(payload, query="", status=200):
            data = expect_json(request(port, "/transform" + query, "POST", payload), status)
            require(data["inputBytes"] == len(payload), f"incorrect UTF-8 byte count: {data}")
            require(data["outstandingAllocations"] == 0, f"guest allocations leaked: {data}")
            return data

        sample = "café 東京"
        payload = sample.encode()
        reference = check(["node", "-e", 'console.log(process.argv[1].replace(/[a-z]/g,c=>c.toUpperCase()))',
                           sample], directory, env)
        normal = transform(payload)
        growth = transform(payload, "?mode=grow")
        require(normal["value"] == reference and growth["value"] == reference,
                "guest result differs from JavaScript reference")
        require(normal["growthBytes"] == 0 and growth["growthBytes"] == 65536,
                f"unexpected memory growth across the guest call: {normal} versus {growth}")
        rejected = transform(b"\xff", status=422)
        corrupt = transform(payload, "?mode=invalid-output", status=500)
        require(rejected["error"] == "guest_rejected_input" and corrupt["error"] == "guest_output_error",
                "wrong guest failure classification")
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(transform, item, "?overlap=1") for item in (b"alpha", b"beta")]
            overlapping = [future.result() for future in futures]
        require([row["value"] for row in overlapping] == ["ALPHA", "BETA"], "guest state crossed requests")
        require(any(row["overlapObserved"] for row in overlapping), "requests did not overlap in one isolate")

    return {**common(name, binary, env, "Rust core module with direct TypeScript ABI"),
            "checks": {"javascript_reference": reference, "normal": normal, "growth": growth,
                       "guest_rejection": rejected, "output_decode_error": corrupt, "overlap": overlapping}}


def d1(scratch, env, install):
    name = "rust-worker-d1"
    directory = EXAMPLES / name
    binary = wrangler(name, env, install)
    state = scratch / "d1"
    persist = ("--persist-to", str(state))
    check([binary, "d1", "migrations", "apply", "wasm-engineering-local", "--local", *persist],
          directory, env)

    with local_worker(binary, directory, env, scratch / "first.log", *persist) as port:
        def put(key, payload):
            return request(port, "/records/" + key, "PUT", payload, {"Content-Type": "application/json"})

        def get(key):
            return expect_json(request(port, "/records/" + key), 200)

        first = expect_json(put("primary", b'{"value":"persisted"}'), 200)
        require(first == {"value": "persisted"} and get("primary") == first, "D1 read did not match write")
        malformed = put("primary", b'{"value":')
        require(malformed["status"] == 400 and get("primary") == first, "malformed write changed D1 data")
        with ThreadPoolExecutor(max_workers=2) as pool:
            writes = [pool.submit(put, key, json.dumps({"value": key}).encode()) for key in ("left", "right")]
            require([expect_json(f.result(), 200) for f in writes] == [{"value": "left"}, {"value": "right"}],
                    "concurrent D1 writes failed")

    with local_worker(binary, directory, env, scratch / "restart.log", *persist) as port:
        after_restart = {key: expect_json(request(port, "/records/" + key), 200)
                         for key in ("primary", "left", "right")}
        require(after_restart == {"primary": first, "left": {"value": "left"}, "right": {"value": "right"}},
                f"D1 restart lost records: {after_restart}")

    return {**common(name, binary, env, "complete Rust Worker with generated Wasm/JS and D1 binding"),
            "checks": {"migration": "0001_records.sql", "first_write": first,
                       "malformed_status": malformed["status"], "after_restart": after_restart}}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def inventory(artifact, env):
    script = """
    const fs = require("node:fs");
    const module = new WebAssembly.Module(fs.readFileSync(process.argv[1]));
    console.log(JSON.stringify({
      imports: WebAssembly.Module.imports(module), exports: WebAssembly.Module.exports(module)
    }));
    """
    return {**json.loads(check(["node", "-e", script, str(artifact)], artifact.parent, env)),
            "sha256": digest(artifact)}


def clean_build(name, directory, env):
    source = EXAMPLES / name
    directory.mkdir()
    for filename in SOURCE_FILES:
        shutil.copyfile(source / filename, directory / filename)
    shutil.copytree(source / "src", directory / "src")
    # Both builds compile in their own target directory even in a shell that
    # configured a shared Cargo build cache.
    clean_env = dict(env, CARGO_TARGET_DIR=str(directory / "target"))
    check(["npm", "run", "build"], directory, clean_env)
    artifact = directory / COMPAT_FIXTURES[name]
    generated = {path.relative_to(directory).as_posix(): digest(path)
                 for path in sorted(artifact.parent.glob("*.js"))}
    require(bool(generated), f"{name}: generated JavaScript missing")
    return {"wasm": inventory(artifact, env), "generated_javascript": generated}


def local_config(directory, name, flags=(), main=None):
    config = read_json(directory / "wrangler.jsonc")
    config.pop("build")
    config["compatibility_flags"] = list(flags)
    if main is not None:
        config["main"] = main
    path = directory / f"{name}.json"
    write_json(path, config)
    return path


def bundle(binary, directory, config, name, env):
    output = directory / f"dist-{name}"
    check([binary, "deploy", "--config", str(config), "--dry-run", "--outdir", str(output)],
          directory, env)
    paths = {path.relative_to(output).as_posix(): path
             for path in sorted(output.rglob("*")) if path.is_file()}
    require("index.js" in paths and any(name.endswith(".wasm") for name in paths),
            f"{name}: dry run did not emit JavaScript and a separate Wasm module")
    raw = {name: digest(path) for name, path in paths.items()}
    comparison = dict(raw)
    if "README.md" in paths:
        readme = paths["README.md"].read_text()
        stable = re.sub(r"(?<= generated at )\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z(?=\.$)",
                        "<timestamp>", readme)
        comparison["README.md"] = sha256(stable.encode()).hexdigest()
    fixture_paths = sorted({str(directory.resolve()), str(directory)}, key=len, reverse=True)

    def normalize_path(value):
        # macOS often prints both the lexical /var path and its /private/var
        # resolution. Replace the longer spelling before the shorter suffix.
        for prefix in fixture_paths:
            value = value.replace(prefix + "/", "<fixture>/")
        return value

    for name, path in paths.items():
        if path.suffix != ".map":
            continue
        source_map = read_json(path)

        if "sourceRoot" in source_map:
            source_map["sourceRoot"] = normalize_path(source_map["sourceRoot"])
        source_map["sources"] = [normalize_path(value) for value in source_map["sources"]]
        comparison[name] = sha256(json.dumps(source_map, sort_keys=True).encode()).hexdigest()
    return {"raw": raw, "comparison": comparison}


def matrix_case(name, directory, binary, entry, artifact_hash, env, flags=()):
    config = local_config(directory, name, flags)
    files = bundle(binary, directory, config, name, env)
    require(artifact_hash in [value for key, value in files["raw"].items() if key.endswith(".wasm")],
            f"{name}: packaged Wasm differs from the generated artifact")
    with local_worker(binary, directory, env, directory / f"{name}.log",
                      "--config", str(config), ready="/", expected="42") as port:
        response = request(port)
        require(response == {"status": 200, "body": "42"}, f"{name}: wrong Worker response")
    return {"name": name, "toolchain": versions(binary, directory, env),
            "entrypoint": entry, "compatibility_flags": list(flags),
            "bundle": files, "smoke": response}


def mismatched_artifact(directory, wrong, binary, env):
    shutil.copyfile(EXAMPLES / "worker-compat/mismatch.ts", directory / "mismatch.ts")
    shutil.copyfile(wrong, directory / "incompatible.wasm")
    config = local_config(directory, "mismatch", main="mismatch.ts")
    with local_worker(binary, directory, env, directory / "mismatch.log",
                      "--config", str(config)) as port:
        data = expect_json(request(port), 422)
    require(data["kind"] in {"LinkError", "TypeError"} and "import" in data["message"].lower()
            and "./index_bg.js" in data["message"], f"unexpected mismatch diagnosis: {data}")
    return {"status": 422, **data}


def compatibility(scratch, env, install):
    previous = wrangler("worker-compat", env, install)
    receipts = {}
    for name in COMPAT_FIXTURES:
        binary = wrangler(name, env, install)
        first, second = (scratch / f"{name}-{suffix}" for suffix in ("a", "b"))
        compiled = clean_build(name, first, env)
        rebuilt = clean_build(name, second, env)
        require(compiled == rebuilt, f"{name}: clean builds differ: {compiled} versus {rebuilt}")
        config = read_json(first / "wrangler.jsonc")
        artifact_hash = compiled["wasm"]["sha256"]
        baseline = matrix_case("baseline", first, binary, config["main"], artifact_hash, env)
        other_config = local_config(second, "baseline")
        other_bundle = bundle(binary, second, other_config, "baseline", env)
        changed = {key for key in other_bundle["comparison"].keys() | baseline["bundle"]["comparison"].keys()
                   if other_bundle["comparison"].get(key) != baseline["bundle"]["comparison"].get(key)}
        require(other_bundle["comparison"] == baseline["bundle"]["comparison"],
                f"{name}: clean dry-run bundles differ after normalizing Wrangler metadata: {sorted(changed)}")
        raw_differences = [key for key, value in other_bundle["raw"].items()
                           if value != baseline["bundle"]["raw"][key]]
        cases = [
            baseline,
            matrix_case("earlier-wrangler", first, previous, config["main"], artifact_hash, env),
            matrix_case("legacy-module-registry", first, binary, config["main"], artifact_hash, env,
                        ("legacy_module_registry",)),
        ]
        receipt = common(name, binary, env, "compiled Wasm with generated JavaScript")
        if name == "rust-module":
            receipt["artifact_type"] = "Rust core module with generated TypeScript Worker glue"
        else:
            receipt["artifact_type"] = "complete Rust Worker with generated JavaScript entrypoint"
        receipts[name] = {**receipt, "two_clean_builds_identical": True, "artifact": compiled, "cases": cases,
                          "second_baseline_bundle": other_bundle, "raw_bundle_differences": raw_differences}

    binary = wrangler("rust-module", env, False)
    mismatch = mismatched_artifact(scratch / "rust-module-a",
                                   scratch / "rust-worker-a" / COMPAT_FIXTURES["rust-worker"], binary, env)
    return {"host": "local workerd", "wasm_bindgen": check(["wasm-bindgen", "--version"], scratch, env),
            "worker_build": check(["worker-build", "--version"], scratch, env),
            "fixtures": receipts, "mismatched_glue": mismatch}


SCENARIOS = {"worker-abi": abi, "worker-compat": compatibility, "rust-worker-d1": d1}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=[*SCENARIOS, "all"])
    parser.add_argument("output", type=Path)
    parser.add_argument("--install", action="store_true", help="install pinned npm dependencies with npm ci")
    args = parser.parse_args()
    names = SCENARIOS if args.scenario == "all" else [args.scenario]
    passed = True
    for name in names:
        with TemporaryDirectory(prefix=f"{name}-") as temp:
            scratch = Path(temp)
            env = dict(os.environ, WRANGLER_SEND_METRICS="false",
                       WRANGLER_LOG_PATH=str(scratch / "wrangler.log"))
            try:
                result = SCENARIOS[name](scratch, env, args.install)
                write_json(args.output / f"{name}.json", {
                    "schema": 1, "scenario": name, "passed": True,
                    "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), **result,
                })
                print(f"{name}: passed")
            except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
                failure(args.output, name, exc)
                passed = False
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
