"""Issue and consume a local approval receipt using the existing CMS verifier."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from prepare_discovery import IMPORTS, QA, fixture_destination

GUIDE = {
    "path": "cloudflare/guest-capabilities.md",
    "uuid": "c465ab14-f832-4652-b4db-d79f2a1da6d7",
    "source_ids": ["js", "sandbox", "bundle", "cms"],
}


def command(*argv, cwd=None, data=None):
    return subprocess.run(
        argv, input=data, cwd=cwd, stdout=subprocess.PIPE, check=True, timeout=30
    ).stdout


def approval(source, package, workerd, signed):
    destination = fixture_destination(source)
    manifest, modules = signed.verified_package(package, destination)
    imports = json.loads(command(
        "node", "-e",
        "const bytes = require('node:fs').readFileSync(0); "
        "console.log(JSON.stringify(WebAssembly.Module.imports(new WebAssembly.Module(bytes))));",
        data=modules["arithmetic_bg.wasm"],
    ))
    if imports != IMPORTS:
        raise ValueError(f"Wasm imports outside the approved policy: {imports}")
    runtime = {
        "host": "local workerd",
        "platform": platform.platform(),
        "node_inspection": command("node", "--version").decode().strip(),
        "workerd": command(workerd, "--version").decode().strip(),
        "workerd_sha256": sha256(Path(workerd).resolve().read_bytes()).hexdigest(),
        "compiler": "rustc 1.100.1 (20ddd0171 2026-11-25), recorded build",
        "binding_generator": "wasm-bindgen 0.2.130, recorded build",
        "target": "wasm32-unknown-unknown",
        "binary_format": "core WebAssembly v1 with JS entry and wasm-bindgen ES module",
        "settings": signed.SETTINGS,
    }
    record = {
        "schema_version": 1,
        "format": "wasm-security/local-approval/v1",
        "decision": "approved for local arithmetic execution",
        "source": {**GUIDE, "source_ids": ["js", "sandbox", "bundle"]}
        if (source / "examples/worker-security/target.json").is_file() else GUIDE,
        "identity": {
            "method": "OpenSSL CMS SHA-256 with independently enrolled issuer and signer",
            "openssl": command(signed.openssl(), "version").decode().strip(),
            "issuer_pem_sha256": sha256((signed.TRUST / "issuer.pem").read_bytes()).hexdigest(),
            "producer_pem_sha256": sha256((signed.TRUST / "producer.pem").read_bytes()).hexdigest(),
            "producer_subject": command(
                signed.openssl(), "x509", "-in", str(signed.TRUST / "producer.pem"), "-noout", "-subject"
            ).decode().strip(),
        },
        "manifest_sha256": manifest,
        "modules": signed.inventory(modules),
        "policy": {
            "imports": imports,
            "bindings": [],
            "arithmetic_workload": "GET / with fixture operands 20 and 22; request bytes are unused",
            "resource_limit_evidence": "Separate ABI Worker checks bound input to 4096 bytes",
        },
        "runtime": runtime,
    }
    return record, modules


def consume(record, modules, workerd):
    with TemporaryDirectory(prefix="wasm-security-consumer-") as tmp:
        root = Path(tmp)
        (root / "modules").mkdir()
        for name, data in modules.items():
            (root / "modules" / name).write_bytes(data)
        for name in ("worker.capnp", "request.mjs"):
            shutil.copyfile(QA / "fixtures" / name, root / name)
        response = json.loads(command(workerd, "test", "worker.capnp", "request", cwd=root))
    if response != {"status": 200, "body": "42"}:
        raise ValueError(f"unexpected local request result: {response}")
    return {
        "schema_version": 1,
        "format": "wasm-security/integration-receipt/v1",
        "approval_format": record["format"],
        "manifest_sha256": record["manifest_sha256"],
        "imports": record["policy"]["imports"],
        "decision": record["decision"],
        "guide": record["source"],
        "response": response,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("approve", "consume"))
    parser.add_argument("source", type=Path, help="Scratch copy of the installed source")
    parser.add_argument("package", type=Path)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--workerd", required=True, type=Path)
    args = parser.parse_args()
    source = args.source.resolve(strict=True)
    sys.path.insert(0, str(source / "tools"))
    import signed_worker as signed

    try:
        workerd = str(args.workerd.resolve(strict=True))
        record, modules = approval(source, args.package, workerd, signed)
        if args.mode == "approve":
            with args.receipt.open("x") as receipt:
                json.dump(record, receipt, indent=2)
                receipt.write("\n")
            print(f"Approved {record['manifest_sha256']}")
        else:
            expected = json.loads(args.receipt.read_text())
            if expected != record:
                raise ValueError("receipt does not match the verified package, trust policy, and runtime")
            print(json.dumps(consume(record, modules, workerd)))
    except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"Verification stopped: {exc}\n")


if __name__ == "__main__":
    main()
