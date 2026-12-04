#!/usr/bin/env python3
"""Compare an owner-authorized stage request with independently verified artifact data.

This is an artifact handoff check, not release, stage, or deployment authorization.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile


class BridgeError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise BridgeError(message)


def read_object(path, maximum):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise BridgeError("Duplicate JSON key")
            result[key] = value
        return result

    with open(path, "rb") as source:
        data = source.read(maximum + 1)
    require(len(data) <= maximum, "Input is too large")
    value = json.loads(data, object_pairs_hook=unique)
    require(isinstance(value, dict), "Expected JSON object")
    return value


def sha256_file(path):
    result = hashlib.sha256()
    with open(path, "rb") as source:
        for part in iter(lambda: source.read(1024 * 1024), b""):
            result.update(part)
    return result.hexdigest()


def verify(policy_path, authorization_path, repository, repository_id):
    policy = read_object(policy_path, 16384)
    auth = read_object(authorization_path, 65536)
    expected_policy = {"version", "repository", "repository_id", "producer_workflow",
                       "producer_workflow_id", "signer_workflow", "signer_digest",
                       "predicate_type", "bundle_path"}
    require(set(policy) in (expected_policy, expected_policy | {"producer_ref"})
            and type(policy["version"]) is int and policy["version"] == 1,
            "Invalid reviewed artifact policy")
    require(re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository) is not None
            and all(part not in (".", "..") for part in repository.split("/"))
            and re.fullmatch(r"[1-9][0-9]*", repository_id) is not None,
            "Invalid runtime repository identity")
    require(policy["repository"] == repository and policy["repository_id"] == repository_id
            and auth.get("authorized") is True and auth.get("repository_id") == repository_id,
            "Repository or authorization mismatch")
    if "producer_ref" in policy:
        ref = policy["producer_ref"]
        require(isinstance(ref, str) and re.fullmatch(r"refs/heads/[A-Za-z0-9._/-]+", ref) is not None
                and not ref.endswith(".") and ".." not in ref and "//" not in ref
                and all(part and not part.startswith(".") and not part.endswith(".lock")
                        for part in ref.removeprefix("refs/heads/").split("/")),
                "Invalid reviewed producer branch ref")
    workflow = policy["producer_workflow"]
    require(isinstance(workflow, str)
            and re.fullmatch(r"\.github/workflows/[A-Za-z0-9_.-]+\.ya?ml", workflow) is not None
            and auth.get("producer_workflow") == workflow
            and auth.get("producer_workflow_id") == policy["producer_workflow_id"],
            "Producer workflow mismatch")
    require(isinstance(policy["signer_workflow"], str)
            and re.fullmatch(re.escape(repository) + r"/\.github/workflows/[A-Za-z0-9_.-]+\.ya?ml",
                             policy["signer_workflow"]) is not None,
            "Invalid signer workflow")
    for key in ("repository_id", "producer_workflow_id"):
        require(isinstance(policy[key], str) and re.fullmatch(r"[1-9][0-9]*", policy[key]) is not None,
                "Invalid reviewed numeric identity")
    for key in ("producer_run_id", "producer_attempt", "artifact_id"):
        require(isinstance(auth.get(key), str) and re.fullmatch(r"[1-9][0-9]*", auth[key]) is not None,
                "Invalid authorized numeric identity")
    if "pull_request" in auth:
        require(isinstance(auth["pull_request"], str)
                and re.fullmatch(r"[1-9][0-9]*", auth["pull_request"]) is not None,
                "Invalid authorized PR number")
    for key in ("source_sha",):
        require(isinstance(auth.get(key), str) and re.fullmatch(r"[0-9a-f]{40}", auth[key]) is not None,
                "Invalid authorized source")
    require(isinstance(policy["signer_digest"], str)
            and re.fullmatch(r"[0-9a-f]{40}", policy["signer_digest"]) is not None,
            "Invalid reviewed signer revision")
    for key in ("archive_sha256", "bundle_sha256"):
        require(isinstance(auth.get(key), str) and re.fullmatch(r"[0-9a-f]{64}", auth[key]) is not None,
                "Invalid authorized artifact digest")
    require(isinstance(auth.get("attestation_digest"), str)
            and re.fullmatch(r"sha256:[0-9a-f]{64}", auth["attestation_digest"]) is not None,
            "Invalid authorized attestation digest")
    bundle_path = policy["bundle_path"]
    require(isinstance(bundle_path, str) and bundle_path and not bundle_path.startswith("/")
            and "\\" not in bundle_path and all(part not in ("", ".", "..") for part in bundle_path.split("/"))
            and auth.get("bundle_path") == bundle_path, "Invalid or mismatched bundle path")
    require(isinstance(policy["predicate_type"], str) and 0 < len(policy["predicate_type"]) <= 2048
            and not any(character.isspace() or ord(character) < 32 for character in policy["predicate_type"]),
            "Invalid reviewed predicate type")

    verifier = Path(__file__).with_name("verify-artifact.py")
    require(verifier.is_file(), "Artifact verifier unavailable")
    with tempfile.TemporaryDirectory(prefix="repo-init-stage-artifact-") as directory:
        command = [sys.executable, str(verifier),
                   "--repo", repository, "--repository-id", repository_id,
                   "--run", auth["producer_run_id"], "--attempt", auth["producer_attempt"],
                   "--artifact", auth["artifact_id"], "--workflow-id", policy["producer_workflow_id"],
                   "--source-sha", auth["source_sha"], "--signer-workflow", policy["signer_workflow"],
                   "--signer-digest", policy["signer_digest"], "--predicate-type", policy["predicate_type"],
                   "--bundle-path", bundle_path, "--output-dir", directory]
        if "producer_ref" in policy:
            command.extend(["--producer-ref", policy["producer_ref"]])
        if "pull_request" in auth:
            command.extend(["--pull-request", auth["pull_request"]])
        try:
            subprocess.run(command, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except (OSError, subprocess.CalledProcessError) as exc:
            raise BridgeError("Artifact verification failed") from exc
        result_dir = Path(directory)
        record = read_object(result_dir / "artifact-record.json", 65536)
        expected = {"repository": repository, "repository_id": repository_id,
                    "producer_workflow_id": policy["producer_workflow_id"],
                    "producer_run_id": auth["producer_run_id"], "producer_attempt": auth["producer_attempt"],
                    "source_sha": auth["source_sha"], "artifact_id": auth["artifact_id"],
                    "archive_sha256": "sha256:" + auth["archive_sha256"], "bundle_sha256": auth["bundle_sha256"]}
        require(record == expected, "Verified artifact differs from authorization")
        require(sha256_file(result_dir / "bundle") == auth["bundle_sha256"], "Verified bundle differs from authorization")
        identity = read_object(result_dir / "attestation-identity.json", 1024)
        # The verifier checks the signature and derives this versioned identity;
        # this comparison is not an independent signature verification.
        require(set(identity) == {"scheme", "digest"}
                and identity.get("scheme") == "dsse-cert-sha256-v1"
                and identity.get("digest") == auth["attestation_digest"],
                "Verified attestation differs from authorization")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy", required=True)
    parser.add_argument("--authorization", required=True)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--repository-id", required=True)
    args = parser.parse_args()
    try:
        verify(args.policy, args.authorization, args.repository, args.repository_id)
    except (BridgeError, OSError, ValueError, TypeError) as error:
        print(f"Stage artifact blocked: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
