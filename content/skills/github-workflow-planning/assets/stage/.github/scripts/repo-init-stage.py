#!/usr/bin/env python3
"""Validate a stage authorization returned by the configured trusted adapter."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import zipfile


FIELDS = (
    "identity_schema", "repository_id", "pull_request", "mode", "source_sha", "artifact_id",
    "archive_sha256", "producer_workflow", "producer_run_id", "producer_attempt",
    "producer_workflow_id", "producer_job_id", "producer_check_run_id", "producer_run_sha",
    "producer_workflow_sha", "release_notes_digest", "base_repository_id",
    "head_repository_id", "base_ref", "head_ref", "final_head_sha", "release_version",
    "target", "attestation_digest", "bundle_path", "bundle_sha256", "inventory_digest",
)
SQUASH_FIELDS = ("triggering_push_run_id", "triggering_push_attempt", "triggering_push_before_sha",
                 "triggering_push_sha")
MAX_ITEMS = 1000
MAX_ID = (1 << 63) - 1
# The artifact bridge reads at most 65536 bytes. The stricter bound also leaves
# room for the stage-only fields in the receipt's 131072-byte canonical format.
MAX_AUTH_BYTES = 65536


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate stage authorization field")
        result[key] = value
    return result


def load(path):
    with open(path, encoding="utf-8") as stream:
        return json.load(stream, object_pairs_hook=unique_object)


def positive_id(value):
    # Match the receipt's signed 64-bit identity range without parsing an
    # arbitrarily long decimal string from an adapter response.
    return (isinstance(value, str) and re.fullmatch(r"[1-9][0-9]{0,18}", value) is not None
            and int(value) <= MAX_ID)


def package_name(value):
    # Package identifiers are opaque, including scoped npm names; never treat
    # them as filesystem paths. Keep this in sync with the receipt contract.
    if not isinstance(value, str) or len(value) > 255:
        return False
    component = r"[A-Za-z0-9][A-Za-z0-9._+\-]{0,254}"
    if value.startswith("@"):
        parts = value[1:].split("/")
        return len(parts) == 2 and all(re.fullmatch(component, part) for part in parts)
    return re.fullmatch(component, value) is not None


def bundle_path(value):
    # Must match the receipt contract: no absolute/drive paths, control
    # characters, traversal components, or unencodable/oversized names.
    if (not isinstance(value, str) or not value or value.startswith("/")
            or re.match(r"^[A-Za-z]:", value)
            or any(ord(c) < 32 or 127 <= ord(c) <= 159 or c == "\\" for c in value)
            or any(part in ("", ".", "..") for part in value.split("/"))):
        return False
    try:
        return len(value.encode("utf-8")) <= 1024
    except UnicodeError:
        return False


def validate(record):
    if not isinstance(record, dict) or record.get("authorized") is not True:
        raise ValueError("Stage authorization is unavailable or denied")
    if any(not isinstance(record.get(key), str) or not record[key] for key in FIELDS):
        raise ValueError("Stage authorization is missing an identity field")
    if record["mode"] not in ("candidate", "squash"):
        raise ValueError("Unknown stage mode")
    if record["identity_schema"] != "repo-init-stage/v2":
        raise ValueError("Unsupported stage identity schema")
    fields = FIELDS + (SQUASH_FIELDS if record["mode"] == "squash" else ())
    if set(record) != {"authorized", "release_packages", "asset_inventory", *fields}:
        raise ValueError("Stage authorization has missing or unknown identity fields")
    if any(not isinstance(record.get(key), str) or not record[key] for key in fields):
        raise ValueError("Stage authorization is missing an identity field")
    if not all(positive_id(record[key]) for key in
               ("repository_id", "pull_request", "artifact_id", "producer_run_id", "producer_attempt",
                "producer_workflow_id", "producer_job_id", "producer_check_run_id", "base_repository_id", "head_repository_id")):
        raise ValueError("Invalid numeric identity")
    if record["base_repository_id"] != record["repository_id"] or record["head_repository_id"] != record["repository_id"]:
        raise ValueError("Release PR must originate in the authorized repository")
    for key in ("base_ref", "head_ref"):
        ref = record[key]
        if (not ref.startswith("refs/heads/") or len(ref) > 255 or ".." in ref or "@{" in ref
                or any(not (32 < ord(c) < 127) or c in "~^:?*[\\\\" for c in ref)
                or any(not part or part.startswith(".") or part.endswith((".", ".lock"))
                       for part in ref.split("/"))):
            raise ValueError("Invalid full branch ref")
    if not re.fullmatch(r"\.github/workflows/[A-Za-z0-9._\-]{1,128}\.ya?ml", record["producer_workflow"]):
        raise ValueError("Invalid producer workflow path")
    if (len(record["release_version"]) > 64
            or not re.fullmatch(r"v(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)", record["release_version"])):
        raise ValueError("Invalid stable release version")
    if not all(re.fullmatch(r"[0-9a-f]{40}", record[key]) for key in
               ("source_sha", "final_head_sha", "producer_run_sha", "producer_workflow_sha")):
        raise ValueError("Invalid source or producer revision")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", record["release_notes_digest"]):
        raise ValueError("Invalid reviewed release notes digest")
    if record["mode"] == "candidate" and record["source_sha"] != record["final_head_sha"]:
        raise ValueError("Candidate source differs from final head")
    if record["mode"] == "squash":
        if not all(positive_id(record[key])
                   for key in ("triggering_push_run_id", "triggering_push_attempt")):
            raise ValueError("Invalid triggering push run")
        if not all(re.fullmatch(r"[0-9a-f]{40}", record[key])
                   for key in ("triggering_push_before_sha", "triggering_push_sha")):
            raise ValueError("Invalid triggering push commits")
    if not re.fullmatch(r"[0-9a-f]{64}", record["archive_sha256"]):
        raise ValueError("Invalid artifact digest")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", record["attestation_digest"]):
        raise ValueError("Invalid attestation digest")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", record["inventory_digest"]):
        raise ValueError("Invalid asset inventory digest")
    target = record["target"]
    if len(target) > 512 or any(not (32 < ord(c) < 127) for c in target):
        raise ValueError("Invalid target identifier")
    packages = record["release_packages"]
    if (type(packages) is not list or not 0 < len(packages) <= MAX_ITEMS
            or not all(package_name(name) for name in packages)
            or packages != sorted(set(packages))):
        raise ValueError("Invalid canonical release package set")
    assets = record["asset_inventory"]
    if type(assets) is not list or not 0 < len(assets) <= MAX_ITEMS:
        raise ValueError("Missing canonical asset inventory")
    for asset in assets:
        if (type(asset) is not dict or set(asset) != {"name", "size", "sha256"}
                or not isinstance(asset["name"], str)
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+\-]{0,254}", asset["name"])
                or type(asset["size"]) is not int or not 0 <= asset["size"] <= MAX_ID
                or not isinstance(asset["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", asset["sha256"])):
            raise ValueError("Invalid asset inventory entry")
    names = [asset["name"] for asset in assets]
    if names != sorted(set(names)):
        raise ValueError("Asset inventory is not in canonical order")
    canonical = json.dumps(assets, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("utf-8")
    if "sha256:" + hashlib.sha256(canonical).hexdigest() != record["inventory_digest"]:
        raise ValueError("Asset inventory digest mismatch")
    if not re.fullmatch(r"[0-9a-f]{64}", record["bundle_sha256"]):
        raise ValueError("Invalid attestation subject digest")
    if not bundle_path(record["bundle_path"]):
        raise ValueError("Invalid bundle path")
    identity = {key: record[key] for key in (*fields, "release_packages", "asset_inventory")}
    # Match the exact bytes emitted by authorize() and consumed by the bridge.
    encoded = (json.dumps({"authorized": True, **identity}, sort_keys=True) + "\n").encode("utf-8")
    if len(encoded) > MAX_AUTH_BYTES:
        raise ValueError("Stage authorization is too large")
    return identity


def authorize(args):
    # The adapter is trusted controller code from the pinned protected checkout.
    # It must re-read every policy and provenance fact on each invocation.
    completed = subprocess.run([args.adapter, args.request], check=True, stdout=subprocess.PIPE, text=True)
    current = validate(json.loads(completed.stdout, object_pairs_hook=unique_object))
    if current["repository_id"] != args.repository_id:
        raise ValueError("Stage authorization is for a different repository")
    if args.previous and validate(load(args.previous)) != current:
        raise ValueError("Stage authorization changed while queued")
    Path(args.output).write_text(json.dumps({"authorized": True, **current}, sort_keys=True) + "\n", encoding="utf-8")


def stage_identity(args):
    values = (args.check_run_id, args.run_id, args.run_attempt, args.github_run_id, args.github_run_attempt)
    if (not all(positive_id(value) for value in values)
            or args.run_id != args.github_run_id or args.run_attempt != args.github_run_attempt):
        raise ValueError("Stage job or run identity is invalid")


def file_digest(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def check_archive(authorization, path):
    if file_digest(path) != authorization["archive_sha256"]:
        raise ValueError("Downloaded archive does not match the verified predicate")


def archive(args):
    authorization = validate(load(args.authorization))
    check_archive(authorization, args.archive)
    with zipfile.ZipFile(args.archive) as archive_file:
        entries = [entry for entry in archive_file.infolist() if entry.filename == authorization["bundle_path"]]
        if len(entries) != 1 or entries[0].is_dir():
            raise ValueError("Bundle path must identify exactly one file")
        digest = hashlib.sha256()
        with archive_file.open(entries[0]) as bundle, open(args.bundle_output, "wb") as output:
            for chunk in iter(lambda: bundle.read(1024 * 1024), b""):
                digest.update(chunk)
                output.write(chunk)
        if digest.hexdigest() != authorization["bundle_sha256"]:
            Path(args.bundle_output).unlink(missing_ok=True)
            raise ValueError("Bundle bytes do not match the attestation subject")


def recheck_bundle(args):
    authorization = validate(load(args.authorization))
    if file_digest(args.bundle) != authorization["bundle_sha256"]:
        raise ValueError("Bundle bytes changed before deployment")


def recheck_archive(args):
    authorization = validate(load(args.authorization))
    check_archive(authorization, args.archive)


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    decision = sub.add_parser("authorize")
    decision.add_argument("--adapter", required=True)
    decision.add_argument("--request", required=True)
    decision.add_argument("--repository-id", required=True)
    decision.add_argument("--previous")
    decision.add_argument("--output", required=True)
    identity = sub.add_parser("check-stage-identity")
    identity.add_argument("--check-run-id", required=True)
    identity.add_argument("--run-id", required=True)
    identity.add_argument("--run-attempt", required=True)
    identity.add_argument("--github-run-id", required=True)
    identity.add_argument("--github-run-attempt", required=True)
    download = sub.add_parser("verify-archive")
    download.add_argument("--authorization", required=True)
    download.add_argument("--archive", required=True)
    download.add_argument("--bundle-output", required=True)
    bundle = sub.add_parser("recheck-bundle")
    bundle.add_argument("--authorization", required=True)
    bundle.add_argument("--bundle", required=True)
    evidence = sub.add_parser("recheck-archive")
    evidence.add_argument("--authorization", required=True)
    evidence.add_argument("--archive", required=True)
    args = parser.parse_args()
    try:
        {"authorize": authorize, "check-stage-identity": stage_identity, "verify-archive": archive,
         "recheck-bundle": recheck_bundle, "recheck-archive": recheck_archive}[args.command](args)
    except (ValueError, OSError, subprocess.CalledProcessError, zipfile.BadZipFile) as error:
        print(f"Stage blocked: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
