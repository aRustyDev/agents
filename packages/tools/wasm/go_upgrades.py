"""Compare two compiler distributions per language and two Wrangler lockfiles on loopback."""
import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import platform
import shutil
from tempfile import TemporaryDirectory

from layout import example
from examples import check, request
from sources import read_json, write_json
from worker_scenarios import (bundle, digest, expect_json, inventory, local_worker,
                              require, versions, wrangler)

PINS = {"go": ("1.26.10", "1.27.4"), "tinygo": ("0.44.0", "0.45.0")}
GLUE = {"go": ("GOROOT", "lib/wasm/wasm_exec.js"), "tinygo": ("TINYGOROOT", "targets/wasm_exec.js")}


def compiler_path(family, slot):
    key = family.upper() + ("_BASELINE" if slot == 0 else "_CANDIDATE")
    path = os.getenv(key) or (shutil.which(family) if slot else None)
    require(path and Path(path).is_file(), f"set {key} to the {family} {PINS[family][slot]} executable")
    return Path(path).absolute()


def build(family, slot, directory, env):
    compiler = compiler_path(family, slot)
    go = compiler_path("go", slot)
    paths = [str(compiler.parent), str(go.parent), env["PATH"]]
    build_env = dict(env, PATH=os.pathsep.join(paths), GOTOOLCHAIN="local", GOFLAGS="")
    for name in ("GOROOT", "TINYGOROOT", "GOOS", "GOARCH"):
        build_env.pop(name, None)
    version = check([family, "version"], directory, build_env)
    want = PINS[family][slot]
    token = "go" + want if family == "go" else want
    require(token in version.split(), f"expected {family} {want}, got {version}")
    go_version = check(["go", "env", "GOVERSION"], directory, build_env)
    require(go_version == "go" + PINS["go"][slot], f"unexpected Go frontend {go_version}")
    for filename in ("main.go", "build.sh"):
        shutil.copyfile(EXAMPLES / family / filename, directory / filename)
    shutil.copyfile(EXAMPLES / family / "worker.ts", directory / "index.ts")
    check(["sh", "build.sh"], directory, build_env)
    variable, relative = GLUE[family]
    upstream = Path(check([family, "env", variable], directory, build_env)) / relative
    glue = digest(directory / "build/wasm_exec.js")
    require(glue == digest(upstream), "packaged glue did not come from the selected distribution")
    artifact = inventory(directory / "build/main.wasm", env)
    require({"name": "add", "kind": "function"} in artifact["exports"], "guest missing add export")
    return {"compiler": version, "go_frontend": go_version, "glue_path": relative, "glue_sha256": glue,
            "target": "GOOS=js GOARCH=wasm" if family == "go" else "wasm -buildmode=c-shared",
            "artifact": artifact}


def matched(directory, binary, label, env, sha):
    cfg = directory / "wrangler.json"
    output = bundle(binary, directory, cfg, label, env)["raw"]
    payload = {key: value for key, value in output.items() if key.endswith((".js", ".wasm"))}
    require([v for k, v in payload.items() if k.endswith(".wasm")] == [sha], "dry-run Wasm differs")
    with local_worker(binary, directory, env, directory / (label + ".log"), "--config", str(cfg),
                      ready="/", expected="42") as port:
        responses = [request(port) for _ in range(3)]
    require(all(r == {"status": 200, "body": "42"} for r in responses), f"wrong responses {responses}")
    return {"toolchain": versions(binary, directory, env), "payload": payload, "requests": responses}


def compare_payloads(old, new):
    def hashes(case, suffix):
        return sorted(v for k, v in case["payload"].items() if k.endswith(suffix))
    return {label: hashes(old, suffix) != hashes(new, suffix)
            for label, suffix in (("javascript_changed", ".js"), ("wasm_changed", ".wasm"))}


def mismatch(directory, other, binary, env):
    # Each generated directory is disposable; perform controls only after matched runs.
    shutil.copyfile(other / "build/wasm_exec.js", directory / "build/wasm_exec.js")
    shutil.copyfile(example("worker-compat/glue-control.ts"), directory / "index.ts")
    with local_worker(binary, directory, env, directory / "control.log") as port:
        result = expect_json(request(port), 422)
    require(result["phase"] == "instantiate" and result["kind"] in ("TypeError", "LinkError")
            and result["missing"] and any(i["module"] in result["message"] or i["name"] in result["message"]
                                          for i in result["missing"]), f"unexpected mismatch {result}")
    return {"status": 422, "wrong_glue_sha256": digest(directory / "build/wasm_exec.js"), **result}


def run(root, env, install):
    binaries = [wrangler(f, env, install) for f in ("worker-compat", "go")]
    require([versions(b, root, env)["wrangler"] for b in binaries] == ["4.169.0", "4.170.0"],
            "Wrangler checkout differs from the matrix pins")
    rows, changes = {}, {}
    for family in PINS:
        rows[family] = []
        for slot, version in enumerate(PINS[family]):
            directory = root / (family + version)
            directory.mkdir()
            row = build(family, slot, directory, env)
            config = read_json(EXAMPLES / family / "wrangler.jsonc")
            config["main"] = "index.ts"
            write_json(directory / "wrangler.json", config)
            row.update(compatibility_date=config["compatibility_date"], flags=config.get("compatibility_flags", []))
            row["wrangler_cases"] = [matched(directory, binary, str(i), env, row["artifact"]["sha256"])
                                     for i, binary in enumerate(binaries)]
            row["wrangler_payload_delta"] = compare_payloads(*row["wrangler_cases"])
            rows[family].append(row)
        old, new = rows[family]
        delta = {}
        for key in ("imports", "exports"):
            def names(row):
                return {tuple(item.get(k, "") for k in ("module", "name", "kind")) for item in row["artifact"][key]}
            before, after = names(old), names(new)
            delta[key] = {"added": sorted(after - before), "removed": sorted(before - after)}
        delta["packaged_by_wrangler"] = {a["toolchain"]["wrangler"]: compare_payloads(a, b)
                                          for a, b in zip(old["wrangler_cases"], new["wrangler_cases"])}
        changes[family] = {**delta, "glue_changed": old["glue_sha256"] != new["glue_sha256"],
                           "wasm_changed": old["artifact"]["sha256"] != new["artifact"]["sha256"]}
    controls = {}
    for family, other in (("go", "tinygo"), ("tinygo", "go")):
        directory = root / (family + PINS[family][1])
        # The other family's baseline stays pristine in both controls.
        controls[family] = mismatch(directory, root / (other + PINS[other][0]), binaries[1], env)
    return {"schema": 1, "scenario": "go-upgrades", "host": "local workerd", "platform": platform.platform(),
            "passed": True, "rows": rows, "compiler_deltas": changes, "wrong_family_controls": controls,
            "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--install", action="store_true", help="npm ci the two Wrangler fixtures")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="wasm-go-upgrades-") as scratch:
        env = dict(os.environ, WRANGLER_SEND_METRICS="false", WRANGLER_LOG_PATH=scratch + "/wrangler.log")
        write_json(args.receipt, run(Path(scratch), env, args.install))
    print(args.receipt)
