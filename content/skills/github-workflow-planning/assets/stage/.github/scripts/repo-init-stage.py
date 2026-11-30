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
    "repository_id", "pull_request", "mode", "source_sha", "artifact_id",
    "archive_sha256", "producer_workflow", "producer_run_id", "producer_attempt",
    "target", "attestation_digest", "bundle_path", "bundle_sha256", "inventory_digest",
)


def load(path):
    with open(path, encoding="utf-8") as stream:
        return json.load(stream)


def validate(record):
    if not isinstance(record, dict) or record.get("authorized") is not True:
        raise ValueError("Stage authorization is unavailable or denied")
    if any(not isinstance(record.get(key), str) or not record[key] for key in FIELDS):
        raise ValueError("Stage authorization is missing an identity field")
    if record["mode"] not in ("candidate", "squash"):
        raise ValueError("Unknown stage mode")
    if not all(record[key].isdigit() and int(record[key]) > 0 for key in ("repository_id", "pull_request", "artifact_id", "producer_run_id", "producer_attempt")):
        raise ValueError("Invalid numeric identity")
    if not re.fullmatch(r"[0-9a-f]{40}", record["source_sha"]):
        raise ValueError("Invalid source SHA")
    if not re.fullmatch(r"[0-9a-f]{64}", record["archive_sha256"]):
        raise ValueError("Invalid artifact digest")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", record["attestation_digest"]):
        raise ValueError("Invalid attestation digest")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", record["inventory_digest"]):
        raise ValueError("Invalid asset inventory digest")
    if not re.fullmatch(r"[0-9a-f]{64}", record["bundle_sha256"]):
        raise ValueError("Invalid attestation subject digest")
    path = record["bundle_path"]
    if path.startswith("/") or "\\" in path or any(part in ("", ".", "..") for part in path.split("/")):
        raise ValueError("Invalid bundle path")
    return {key: record[key] for key in FIELDS}


def authorize(args):
    # The adapter is trusted controller code from the pinned protected checkout.
    # It must re-read every policy and provenance fact on each invocation.
    completed = subprocess.run([args.adapter, args.request], check=True, stdout=subprocess.PIPE, text=True)
    current = validate(json.loads(completed.stdout))
    if current["repository_id"] != args.repository_id:
        raise ValueError("Stage authorization is for a different repository")
    if args.previous and validate(load(args.previous)) != current:
        raise ValueError("Stage authorization changed while queued")
    Path(args.output).write_text(json.dumps({"authorized": True, **current}, sort_keys=True) + "\n", encoding="utf-8")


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
        {"authorize": authorize, "verify-archive": archive,
         "recheck-bundle": recheck_bundle, "recheck-archive": recheck_archive}[args.command](args)
    except (ValueError, OSError, subprocess.CalledProcessError, zipfile.BadZipFile) as error:
        print(f"Stage blocked: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
