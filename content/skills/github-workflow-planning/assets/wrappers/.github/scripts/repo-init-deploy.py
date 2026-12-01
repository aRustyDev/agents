#!/usr/bin/env python3
"""Validate the trusted owner's exact deployment handoff before target writes."""
import argparse
import hashlib
import json
import os
import re
import sys


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate deployment authorization field")
        result[key] = value
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--role", choices=("preview", "dev", "prod"), required=True)
    parser.add_argument("--authorization", required=True)
    parser.add_argument("--bundle", required=True)
    args = parser.parse_args()
    try:
        with open(args.authorization, encoding="utf-8") as source:
            record = json.load(source, object_pairs_hook=unique_object)
        if not isinstance(record, dict) or record.get("authorized") is not True:
            raise ValueError("Missing trusted authorization")
        expected = {
            "repository_id": os.environ["GITHUB_REPOSITORY_ID"],
            "producer_run_id": os.environ["PRODUCER_RUN"],
            "producer_attempt": os.environ["PRODUCER_ATTEMPT"],
            "source_sha": os.environ["SOURCE_SHA"],
            "target": os.environ["TARGET"],
            "role": args.role,
        }
        if args.role == "prod":
            expected["release_id"] = os.environ["RELEASE_ID"]
            expected["stable_tag"] = os.environ["STABLE_TAG"]
            if record.get("published_immutable") is not True:
                raise ValueError("Stable release is not verified immutable and published")
            if not re.fullmatch(r"sha256:[0-9a-f]{64}", record.get("inventory_digest", "")):
                raise ValueError("Missing verified stable asset inventory digest")
        else:
            expected["artifact_id"] = os.environ["ARTIFACT_ID"]
        if any(not value or record.get(key) != value for key, value in expected.items()):
            raise ValueError("Verified identity differs from deployment request")
        if not re.fullmatch(r"[0-9a-f]{40}", expected["source_sha"]):
            raise ValueError("Invalid verified source SHA")
        expected_digest = record.get("bundle_sha256", "")
        if not isinstance(expected_digest, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_digest):
            raise ValueError("Missing verified bundle digest")
        digest = hashlib.sha256()
        with open(args.bundle, "rb") as bundle:
            for chunk in iter(lambda: bundle.read(1024 * 1024), b""):
                digest.update(chunk)
        if digest.hexdigest() != expected_digest:
            raise ValueError("Deployment bundle differs from verified bytes")
    except (KeyError, OSError, ValueError, TypeError) as error:
        print(f"Deployment blocked: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
