"""Verify the final three-module Workers package and upload that snapshot as an inactive version."""
import argparse
from layout import example
import ci_provenance
import base64
from datetime import datetime, timezone
from hashlib import sha256
from http.client import HTTPSConnection
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
from uuid import UUID

from sources import read_json, write_json
from worker_scenarios import require, wrangler

FIXTURE = example("worker-security")
TRUST = FIXTURE / "trust"
PACKAGE = FIXTURE / "signed"
ROLES = {"index.js": "entry", "arithmetic.js": "wasm-bindgen-glue", "arithmetic_bg.wasm": "core-wasm"}
SETTINGS = {"main_module": "index.js", "compatibility_date": "2026-12-01", "compatibility_flags": [], "bindings": []}


def openssl():
    brew = Path("/opt/homebrew/opt/openssl@3/bin/openssl")
    return os.environ.get("OPENSSL", str(brew) if brew.is_file() else "openssl")


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def digest(data):
    return sha256(data).hexdigest()


def content_type(name):
    return "application/wasm" if name.endswith(".wasm") else "application/javascript+module"


def target_identity(account, worker):
    require(re.fullmatch("[0-9a-f]{32}", account) and re.fullmatch("[a-z0-9-]{1,55}-staging", worker),
            "invalid staging destination")
    return {"account_id": account, "worker": worker}


def snapshot(directory):
    require(not directory.is_symlink() and {p.name for p in directory.iterdir()} == ROLES.keys(),
            "expected exactly the JS entry, generated glue and Wasm module")
    modules = {}
    for name in ROLES:
        fd = os.open(directory / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            require(stat.S_ISREG(os.fstat(fd).st_mode), f"expected regular module: {name}")
            modules[name] = stream.read()
    return modules


def inventory(modules):
    return {name: {"role": ROLES[name], "content_type": content_type(name),
                   "bytes": len(data), "sha256": digest(data)} for name, data in sorted(modules.items())}


def manifest_bytes(target, modules):
    manifest = {"format": "wasm-engineering/staging-package/v1", "target": target,
                "settings": SETTINGS, "modules": inventory(modules)}
    return (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()


def verify_signature(manifest, signature, issuer, signer, *, at=None):
    # Only operator-provided certificates can be selected as the signer or the trust anchor.
    args = [openssl(), "cms", "-verify", "-binary", "-inform", "DER", "-in", str(signature),
            "-content", "/dev/stdin", "-nointern", "-certfile", str(signer), "-CAfile", str(issuer),
            "-no-CApath", "-no-CAstore", "-verify_retcode"]
    if at is not None:
        args += ["-attime", str(at)]
    result = subprocess.run(args, input=manifest, capture_output=True, check=False)
    require(result.returncode == 0 and result.stdout == manifest, "signature or pinned producer verification failed")


def verified_package(package, target, *, signature=None, at=None):
    manifest = (package / "manifest.json").read_bytes()
    verify_signature(manifest, signature or package / "manifest.p7s", TRUST / "issuer.pem", TRUST / "producer.pem", at=at)
    modules = snapshot(package / "modules")
    # Independently construct the allowed configuration, destination and exact file inventory.
    require(manifest == manifest_bytes(target, modules), "signed target, settings or module bytes differ")
    return digest(manifest), modules


def payload(target, package):
    manifest_digest, modules = verified_package(package, target)
    tag = "sha256:" + manifest_digest
    return tag, {**SETTINGS, "annotations": {"workers/tag": tag}, "modules": [
        {"name": name, "content_type": content_type(name), "content_base64": base64.b64encode(data).decode("ascii")}
        for name, data in modules.items()]}, inventory(modules)


def api_client():
    token = os.environ.get("CLOUDFLARE_API_TOKEN")
    if not token:
        env = dict(os.environ, WRANGLER_SEND_METRICS="false", CI="1")
        binary = wrangler("rust-worker-d1", env, False)
        with tempfile.TemporaryDirectory() as scratch:
            auth = subprocess.run([binary, "auth", "token", "--json"], cwd=scratch, env=env,
                                  capture_output=True, timeout=30, check=False)
        require(auth.returncode == 0, "Wrangler staging authentication failed")
        token = json.loads(auth.stdout)["token"]

    def call(method, path, data=None):
        conn = HTTPSConnection("api.cloudflare.com", timeout=40)
        try:
            conn.request(method, "/client/v4" + path, None if data is None else json.dumps(data),
                         {"Authorization": "Bearer " + token, "Content-Type": "application/json"})
            response = conn.getresponse()
            output = json.loads(response.read())
            if response.status >= 300 or not output.get("success"):
                codes = [e.get("code") for e in output.get("errors", [])]
                raise RuntimeError(f"Cloudflare {method} {path}: HTTP {response.status}, errors {codes}")
            return output["result"]
        finally:
            conn.close()
    return call


def active_versions(call, target):
    base = f"/accounts/{target['account_id']}/workers/scripts/{target['worker']}"
    deployments = call("GET", base + "/deployments")["deployments"]
    latest = max(deployments, key=lambda row: row["created_on"])
    return {"deployment_id": latest["id"], "versions": latest["versions"]}


def read_version(call, base, version_id, tag, expected):
    version_id = str(UUID(version_id))
    version = call("GET", f"{base}/{version_id}?include=modules")
    require(version["id"] == version_id and version["annotations"].get("workers/tag") == tag,
            "version identity or manifest annotation differs")
    for key, value in SETTINGS.items():
        require(version.get(key, [] if key in ("bindings", "compatibility_flags") else None) == value,
                f"version setting differs: {key}")
    modules = version["modules"]
    require(len(modules) == len(ROLES) and {m["name"] for m in modules} == ROLES.keys(), "remote module set differs")
    for module in modules:
        require(module["content_type"] == content_type(module["name"]), "remote module type differs")
    actual = inventory({m["name"]: base64.b64decode(m["content_base64"], validate=True) for m in modules})
    require(actual == expected, "remote module bytes differ")
    return {"version_id": version_id, "number": version["number"], "created_on": version["created_on"],
            "manifest_tag": tag, "settings": SETTINGS, "modules": actual}


def save_journal(path, data):
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as f:
        json.dump(data, f, indent=2, sort_keys=True)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def stage(package, target, path, *, readback_id=None, ci=None, connect=api_client):
    # Verification completes before credentials are requested or any upload can take place.
    tag, body, hashes = payload(target, package)
    provenance = None if readback_id else ci_provenance.verify(ci, hashes)
    call = connect()
    base = f"/accounts/{target['account_id']}/workers/workers/{target['worker']}/versions"
    if readback_id:
        rec = read_json(path)
        require(rec["target"] == target and rec["manifest_tag"] == tag, "journal belongs to a different package")
        require(rec.get("version_id", readback_id) == readback_id, "journal version differs")
        version_id = str(UUID(readback_id))
    else:
        before = active_versions(call, target)
        rec = {"scenario": "signed-staging-package", "target": target, "verified_at": now(), "manifest_tag": tag,
               "traffic_before": before, "ci_provenance": provenance, "passed": False}
        # Reserve the receipt before POST. A retry after an uncertain response must use readback.
        with path.open("x") as journal:
            json.dump(rec, journal, indent=2)
            journal.flush()
            os.fsync(journal.fileno())
        created = call("POST", base, body)
        version_id = str(UUID(created["id"]))
        rec["version_id"] = version_id
        save_journal(path, rec)
    rec["readback"] = read_version(call, base, version_id, tag, hashes)
    rec["version_id"] = version_id
    rec["traffic_after"] = active_versions(call, target)
    rec["readback_at"] = now()
    rec["passed"] = rec["traffic_after"] == rec["traffic_before"]
    save_journal(path, rec)
    require(rec["passed"], "staging traffic changed during the check")
    return rec


def replay(package, target, receipt):
    record = read_json(receipt)
    require(record["passed"] and record["target"] == target, "incomplete staging receipt or different target")
    verified_at = datetime.fromisoformat(record["verified_at"])
    require(verified_at.tzinfo is not None, "missing verification timezone")
    manifest_digest, modules = verified_package(package, target, at=int(verified_at.timestamp()))
    observed = record["readback"]
    tag = "sha256:" + manifest_digest
    require(observed["manifest_tag"] == record["manifest_tag"] == tag, "recorded manifest tag differs")
    require(observed["version_id"] == str(UUID(record["version_id"])) and observed["settings"] == SETTINGS,
            "recorded version or settings differ")
    require(observed["modules"] == inventory(modules), "recorded remote module bytes differ")
    require(record["traffic_before"] == record["traffic_after"] and all(
        v["version_id"] != record["version_id"] for v in record["traffic_after"]["versions"]),
        "unexpected traffic assignment")
    return record["version_id"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["manifest", "verify", "verify-ci", "upload", "readback", "replay"])
    parser.add_argument("package", type=Path)
    parser.add_argument("--target", type=Path, required=True)
    parser.add_argument("--worker", required=True)
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--version")
    parser.add_argument("--ci-policy", type=Path)
    parser.add_argument("--ci-evidence", type=Path)
    parser.add_argument("--upstream-archive", type=Path)
    parser.add_argument("--trusted-root", type=Path)
    args = parser.parse_args()
    ci = None
    if args.operation in {"upload", "verify-ci"}:
        require(args.ci_policy and args.ci_evidence and args.upstream_archive,
                "supply --ci-policy, --ci-evidence and --upstream-archive")
        ci = ci_provenance.Evidence(args.ci_policy, args.ci_evidence, args.upstream_archive, args.trusted_root)
    config = read_json(args.target)
    require(args.worker == config["worker"], "expected the approved staging Worker")
    target = target_identity(config["account_id"], args.worker)
    if args.operation == "manifest":
        with (args.package / "manifest.json").open("xb") as output:
            output.write(manifest_bytes(target, snapshot(args.package / "modules")))
    elif args.operation == "verify":
        print("verified manifest sha256", verified_package(args.package, target)[0])
    elif args.operation == "verify-ci":
        _, _, hashes = payload(target, args.package)
        print(json.dumps(ci_provenance.verify(ci, hashes), sort_keys=True, indent=2))
    elif args.operation == "replay":
        require(args.receipt, "supply the recorded hosted receipt")
        print("verified recorded version", replay(args.package, target, args.receipt))
    else:
        require(args.receipt and (args.operation == "readback") == bool(args.version), "check receipt and version arguments")
        print("verified staging version", stage(args.package, target, args.receipt, readback_id=args.version, ci=ci)["version_id"])


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, ValueError, OSError, KeyError) as error:
        raise SystemExit(str(error))
