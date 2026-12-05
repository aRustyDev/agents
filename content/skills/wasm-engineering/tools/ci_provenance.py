"""Verify a GitHub Actions build record against independently enrolled policy and release bytes."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from sources import ROOT
from worker_scenarios import require

WORKFLOW = ".github/workflows/wasm-worker-build.yml"
ISSUER = "https://token.actions.githubusercontent.com"
PREDICATE = "https://slsa.dev/provenance/v1"
ARCHIVE = "wasm-bindgen-0.2.130-aarch64-apple-darwin.tar.gz"
UPSTREAM_REPO = "wasm-bindgen/wasm-bindgen"
UPSTREAM_TAG = "0.2.130"
UPSTREAM_COMMIT = "c93b8ae848d4d9e6beaeaf9516e18a7cadd818a2"
UPSTREAM_SHA = "b90ddb9357f584b1af897d58ad77e4cce2b48fc17e2a967bc249a87f72809444"
UPSTREAM_URI = f"https://github.com/{UPSTREAM_REPO}/releases/download/{UPSTREAM_TAG}/{ARCHIVE}"


@dataclass(frozen=True)
class Evidence:
    policy: Path
    directory: Path
    archive: Path
    trusted_root: Path | None = None


def gh_json(args):
    proc = subprocess.run(["gh", *args, "--format", "json"], capture_output=True, timeout=120)
    if proc.returncode:
        raise RuntimeError(f"gh {' '.join(args[:2])} rejected evidence: {proc.stderr.decode().strip()}")
    return json.loads(proc.stdout)


def expected_materials():
    import tomllib
    crate = ROOT / "examples/rust-module"
    files = {name: crate / name for name in ("Cargo.lock", "Cargo.toml", "rust-toolchain.toml", "src/lib.rs")}
    files["index.js"] = ROOT / "examples/worker-security/signed/modules/index.js"
    materials = {name: sha256(path.read_bytes()).hexdigest() for name, path in files.items()}
    for package in tomllib.loads(files["Cargo.lock"].read_text())["package"]:
        if "source" in package:
            require(package["source"] == "registry+https://github.com/rust-lang/crates.io-index", "unexpected Cargo registry")
            materials[f"pkg:cargo/{package['name']}@{package['version']}"] = package["checksum"]
    materials[UPSTREAM_URI] = UPSTREAM_SHA
    return materials


def check_policy(policy):
    require(isinstance(policy, dict) and set(policy) == {"repository", "revision", "ref"}, "expected CI policy pins")
    require(re.fullmatch(r"[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+", policy["repository"]) and
            re.fullmatch(r"[a-f0-9]{40}", policy["revision"]) and
            re.fullmatch(r"refs/(heads|tags)/[A-Za-z0-9_./-]+", policy["ref"]), "invalid CI policy pins")


def verify_builder(record_path, bundle, policy, trusted_root):
    repo, revision, ref = (policy[k] for k in ("repository", "revision", "ref"))
    workflow = repo + "/" + WORKFLOW
    args = ["attestation", "verify", str(record_path), "--bundle", str(bundle), "--repo", repo,
            "--cert-identity", f"https://github.com/{workflow}@{ref}",
            "--signer-digest", revision, "--source-digest", revision, "--source-ref", ref,
            "--cert-oidc-issuer", ISSUER, "--deny-self-hosted-runners", "--predicate-type", PREDICATE]
    if trusted_root:
        args += ["--custom-trusted-root", str(trusted_root)]
    results = gh_json(args)
    require(len(results) == 1, "expected one verified CI attestation")
    verified = results[0]["verificationResult"]
    require(verified["verifiedTimestamps"], "CI signing timestamp missing")
    st = verified["statement"]
    require(st["_type"] == "https://in-toto.io/Statement/v1" and st["predicateType"] == PREDICATE and
            st["subject"] == [{"name": "build-record.json", "digest": {
                "sha256": sha256(record_path.read_bytes()).hexdigest()}}], "unexpected signed CI subject")
    cert = verified["signature"]["certificate"]
    return {"issuer": cert["issuer"], "signer": cert["buildSignerURI"], "revision": cert["sourceRepositoryDigest"],
            "runner": cert["runnerEnvironment"], "invocation": cert["runInvocationURI"],
            "verified_timestamps": verified["verifiedTimestamps"]}


def verify_upstream(path):
    require(sha256(path.read_bytes()).hexdigest() == UPSTREAM_SHA, "substituted wasm-bindgen archive")
    result = gh_json(["release", "verify-asset", UPSTREAM_TAG, str(path), "--repo", UPSTREAM_REPO])
    verified = result["verificationResult"]
    statement = verified["statement"]
    subjects = statement["subject"]
    require(statement["predicateType"] == "https://in-toto.io/attestation/release/v0.2" and
            statement["predicate"]["repository"] == UPSTREAM_REPO and statement["predicate"]["tag"] == UPSTREAM_TAG and
            {"name": ARCHIVE, "digest": {"sha256": UPSTREAM_SHA}} in subjects and
            {"uri": f"pkg:github/{UPSTREAM_REPO}@{UPSTREAM_TAG}", "digest": {"sha1": UPSTREAM_COMMIT}} in subjects,
            "upstream release identity, revision or asset differs")
    return {"uri": UPSTREAM_URI, "sha256": UPSTREAM_SHA, "revision": UPSTREAM_COMMIT,
            "attester": verified["signature"]["certificate"]["subjectAlternativeName"]}


def match_record(record, policy, hashes):
    expected = {"format": "wasm-engineering/ci-build/v1", "revision": policy["revision"],
                "materials": expected_materials(), "modules": {k: v["sha256"] for k, v in hashes.items()}}
    require(record == expected, "CI record differs from pinned source, complete materials or shipped modules")


def verify(inputs, hashes):
    require(inputs is not None, "supply independent CI policy, evidence directory and upstream archive before upload")
    policy = json.loads(inputs.policy.read_bytes())
    check_policy(policy)
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        # Use the same snapshot for hashing and cryptographic verification.
        archive = root / ARCHIVE
        archive_bytes = inputs.archive.read_bytes()
        require(sha256(archive_bytes).hexdigest() == UPSTREAM_SHA, "substituted wasm-bindgen archive")
        archive.write_bytes(archive_bytes)
        record = root / "build-record.json"
        data = (inputs.directory / record.name).read_bytes()
        record.write_bytes(data)
        builder = verify_builder(record, inputs.directory / "build-record.sigstore.json", policy, inputs.trusted_root)
        decoded = json.loads(data)
        match_record(decoded, policy, hashes)
        upstream = verify_upstream(archive)
    return {"builder": builder, "upstream": upstream, "record_sha256": sha256(data).hexdigest(),
            "materials": decoded["materials"], "modules": decoded["modules"]}
