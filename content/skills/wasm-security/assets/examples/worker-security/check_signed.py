"""Run the signed-package controls with a transport that counts and forbids network calls."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
shared = ROOT / "tools/shared"
if not shared.is_dir():
    shared = ROOT.parents[2] / "packages/tools/wasm"
sys.path.insert(0, str(shared))
import signed_worker as signed
from sources import read_json, write_json
from worker_scenarios import local_worker, require, versions, wrangler
from examples import request


def cert_info(path):
    result = subprocess.check_output([signed.openssl(), "x509", "-in", path, "-subject", "-issuer",
                                      "-fingerprint", "-sha256", "-noout"], text=True)
    return dict(line.split("=", 1) for line in result.strip().splitlines())


def controls(target, *, historical_time=None):
    package = signed.PACKAGE
    other = signed.FIXTURE / "controls"
    signature = other / "other-producer.p7s"
    wrong_cert = other / "other-producer.pem"
    original = (package / "manifest.json").read_bytes()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        copy = root / "package"
        shutil.copytree(package, copy)
        # The alternate signature is authentic and chains to the same issuer.
        signed.verify_signature(original, signature, signed.TRUST / "issuer.pem", wrong_cert, at=historical_time)
        accepted, parts = signed.verified_package(copy, target, at=historical_time)
        results = {}
        attempts = []
        def forbidden():
            attempts.append("connect")
            raise AssertionError("rejected input reached transport")
        def reject(label, change, reason):
            change()
            try:
                if historical_time is None:
                    signed.stage(copy, target, root / "unexpected-journal", connect=forbidden)
                else:
                    signed.verified_package(copy, target, at=historical_time)
            except RuntimeError as error:
                require(str(error) == reason, "unexpected failure: " + str(error))
                results[label] = {"rejected": True, "reason": reason}
            else:
                raise AssertionError(f"accepted {label}")
            require(not attempts and not (root / "unexpected-journal").exists(), "pre-upload stop violated")
        for name, data in parts.items():
            path = copy / "modules" / name
            reject(name, lambda: path.write_bytes(data + b"\x00"), "signed target, settings or module bytes differ")
            path.write_bytes(data)
        reject("manifest", lambda: (copy / "manifest.json").write_bytes(original + b" "),
               "signature or pinned producer verification failed")
        (copy / "manifest.json").write_bytes(original)
        reject("valid-unexpected-signer", lambda: shutil.copyfile(signature, copy / "manifest.p7s"),
               "signature or pinned producer verification failed")
        shutil.copyfile(package / "manifest.p7s", copy / "manifest.p7s")
        require(signed.verified_package(copy, target, at=historical_time)[0] == accepted, "restoration failed")
    return {"scenario": "signed-package-controls", "verified_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "passed": True, "manifest_sha256": accepted, "openssl": subprocess.check_output(
                [signed.openssl(), "version"], text=True).strip(), "modules": signed.inventory(parts),
            "issuer": cert_info(signed.TRUST / "issuer.pem"), "producer": cert_info(signed.TRUST / "producer.pem"),
            "alternate": cert_info(wrong_cert), "alternate_signature_valid_under_same_issuer": True,
            "controls": results, "transport_connections": len(attempts), "original_verified_after_controls": True}


def smoke(target):
    manifest_hash, modules = signed.verified_package(signed.PACKAGE, target)
    env = dict(os.environ, CI="1", WRANGLER_SEND_METRICS="false")
    binary = wrangler("rust-module", env, False)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "worker"
        folder.mkdir()
        for name, data in modules.items():
            (folder / name).write_bytes(data)
        write_json(folder / "wrangler.json", {"name": "signed-guest-local", "main": "index.js",
                   "compatibility_date": signed.SETTINGS["compatibility_date"], "no_bundle": True,
                   "find_additional_modules": True, "rules": [
                       {"type": "ESModule", "globs": ["arithmetic.js"], "fallthrough": True},
                       {"type": "CompiledWasm", "globs": ["**/*.wasm"], "fallthrough": False}]})
        with local_worker(binary, folder, env, Path(tmp) / "smoke.log", "--inspector-port", "0", ready="/", expected="42") as port:
            result = request(port)
            require(result == {"status": 200, "body": "42"}, "signed arithmetic Worker failed")
        return {"host": "local workerd", "manifest_sha256": manifest_hash,
                "tools": versions(binary, ROOT / "assets/examples/rust-module", env), "response": result}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--target", type=Path, required=True)
    cli.add_argument("--output", type=Path, required=True)
    cli.add_argument("--local-worker", action="store_true")
    args = cli.parse_args()
    t = read_json(args.target)
    result = controls(signed.target_identity(t["account_id"], t["worker"]))
    if args.local_worker:
        result["local_worker"] = smoke(signed.target_identity(t["account_id"], t["worker"]))
    write_json(args.output, result)
    print("Verified the original and rejected five controls before connecting to an upload service.")
