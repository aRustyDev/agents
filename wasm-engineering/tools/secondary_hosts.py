"""Exercise secondary WebAssembly hosts and emit one receipt per successful lane."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "examples/secondary-hosts"
DIAGNOSE = ROOT / "examples/diagnose"


def run(*args, cwd=None, check=True):
    result = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=120)
    if check and result.returncode:
        raise RuntimeError(f"{args[0]} exited {result.returncode}\n{result.stdout}{result.stderr}")
    return result


def output(*args, **kwargs):
    return run(*args, **kwargs).stdout.strip()


def build(source, target):
    run("wasm-tools", "parse", source, "-o", target)
    run("wasm-tools", "validate", target)


def expect(condition, message):
    if not condition:
        raise RuntimeError(message)


def browser(stage, browser_path):
    if not browser_path:
        raise RuntimeError("Set BROWSER_BIN to a Chromium executable or use --browser-bin.")
    core, shared = stage / "core.wasm", stage / "shared.wasm"
    build(DIAGNOSE / "core.wat", core)
    build(FIXTURE / "shared.wat", shared)
    result = json.loads(output("node", FIXTURE / "browser.mjs", browser_path, core, shared))
    playwright = FIXTURE / "node_modules/playwright-core/package.json"
    return {
        "target": "wasm32 core with a JS import, with and without shared memory",
        "node": output("node", "--version"),
        "playwright_core": json.loads(playwright.read_text())["version"],
        **result,
    }


def bun(stage, _browser_path):
    core = stage / "core.wasm"
    build(DIAGNOSE / "core.wat", core)
    shutil.copyfile(FIXTURE / "bun.mjs", stage / "bun.mjs")
    direct = json.loads(output("bun", "run", "bun.mjs", cwd=stage))
    run("bun", "build", "--target=bun", "--outdir=dist", "bun.mjs", cwd=stage)
    bundled = json.loads(output("bun", "run", "dist/bun.js", cwd=stage))
    asset = stage / "dist" / bundled["asset"]
    expect(direct["absolute"] and direct["asset"] == "core.wasm",
           f"Expected an absolute source asset path, got {direct}")
    expect(not bundled["absolute"] and asset.is_file() and asset.name != "core.wasm",
           f"Expected a separate hashed bundle asset, got {bundled}")
    expect(asset.read_bytes() == core.read_bytes(), "Bundling changed the Wasm asset bytes.")
    return {
        "target": "wasm32 core with a JS import; bundled JavaScript target bun",
        "bun": output("bun", "--version"),
        "direct": direct,
        "bundled": bundled,
        "wasm_sha256": sha256(core.read_bytes()).hexdigest(),
    }


def wasmtime_preview1(stage, _browser_path):
    core = stage / "preview1.wasm"
    build(DIAGNOSE / "wasi-preview1.wat", core)
    wat = output("wasm-tools", "print", core)
    expect('(import "wasi_snapshot_preview1" "sched_yield"' in wat
           and '(export "_start"' in wat, "Expected a Preview 1 sched_yield command.")
    result = run("wasmtime", "run", "-C", "cache=n", core)
    expect(not result.stdout and not result.stderr, "Expected a silent Preview 1 command.")
    return {
        "target": "wasm32 core/WASI Preview 1 command",
        "wasmtime": output("wasmtime", "--version"),
        "import": "wasi_snapshot_preview1.sched_yield",
        "entry": "_start",
        "exit": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr,
        "preopened_directories": [],
    }


def component(stage, _browser_path):
    source = FIXTURE / "composition"
    parts = {}
    for name, world, wit in [
        ("provider", "provider", "world.wit"),
        ("consumer", "consumer", "world.wit"),
        ("wrong-provider", "provider", "wrong-provider.wit"),
    ]:
        core = stage / f"{name}.core.wasm"
        parts[name] = stage / f"{name}.wasm"
        run("wasm-tools", "component", "embed", source / wit, "--world", world,
            source / f"{name}.wat", "-o", core)
        run("wasm-tools", "component", "new", core, "-o", parts[name])
        run("wasm-tools", "validate", parts[name])

    composed = stage / "composed.wasm"
    run("wac", "plug", parts["consumer"], "--plug", parts["provider"], "-o", composed)
    run("wasm-tools", "validate", composed)
    wit = output("wasm-tools", "component", "wit", composed)
    expect("export answer: func(input: s32) -> s32;" in wit and "import " not in wit,
           f"Unexpected composed world:\n{wit}")
    rejection = run("wac", "plug", parts["consumer"], "--plug", parts["wrong-provider"],
                    "-o", stage / "rejected.wasm", check=False)
    expect(rejection.returncode and "no matching imports" in rejection.stderr,
           f"Unexplained outcome for the s64 provider: {rejection.stderr}")
    native = output("wasmtime", "run", "-C", "cache=n", "--invoke", "answer(20)", composed)
    expect(native == "42", f"Wasmtime returned {native!r}.")

    jco = FIXTURE / "node_modules/.bin/jco"
    javascript = stage / "javascript"
    run(jco, "transpile", composed, "--name", "composed", "--base64-cutoff", "0",
        "-o", javascript)
    (javascript / "package.json").write_text('{"type":"module"}\n')
    emitted = sorted(path.name for path in javascript.iterdir() if path.name != "package.json")
    expect(any(name.endswith(".wasm") for name in emitted), f"No emitted core Wasm: {emitted}")
    for path in sorted(javascript.glob("*.wasm")):
        wat = output("wasm-tools", "print", path)
        expect(wat.startswith("(module"), f"{path.name} was not a core module.")
    node = json.loads(output("node", source / "run.mjs", javascript / "composed.js"))
    return {
        "target": "wasm32 canonical ABI core inputs, composed Component Model binary, jco ESM plus core Wasm",
        "wit_package": "example:math@0.1.0",
        "wac": output("wac", "--version"),
        "wasmtime": output("wasmtime", "--version"),
        "jco": output(jco, "--version"),
        "jco_base64_cutoff": 0,
        "node": output("node", "--version"),
        "native_answer": int(native),
        "node_answer": node["answer"],
        "composed_world": wit,
        "component_sha256": sha256(composed.read_bytes()).hexdigest(),
        "emitted": emitted,
        "wrong_signed_width": {"exit": rejection.returncode, "stderr": rejection.stderr.strip()},
    }


SCENARIOS = {
    "browser": browser,
    "bun": bun,
    "wasmtime-preview1": wasmtime_preview1,
    "component-compose": component,
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=["all", *SCENARIOS])
    parser.add_argument("receipt_dir", type=Path)
    parser.add_argument("--browser-bin", default=os.environ.get("BROWSER_BIN"))
    args = parser.parse_args()
    args.receipt_dir.mkdir(parents=True, exist_ok=True)
    scenarios = SCENARIOS if args.scenario == "all" else {args.scenario: SCENARIOS[args.scenario]}
    try:
        assembler = output("wasm-tools", "--version")
        for name, scenario in scenarios.items():
            with TemporaryDirectory(prefix=f"wasm-{name}-") as stage:
                receipt = scenario(Path(stage), args.browser_bin)
            path = args.receipt_dir / f"{name}.json"
            evidence = {
                "schema_version": 1,
                "scenario": name,
                "passed": True,
                "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "platform": f"{platform.system()} {platform.machine()}",
                "wasm_tools": assembler,
                **receipt,
            }
            path.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n")
            print(f"{name}: passed ({path})", flush=True)
    except (OSError, subprocess.TimeoutExpired, RuntimeError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
