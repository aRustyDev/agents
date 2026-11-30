#!/usr/bin/env python3
"""Verify one GitHub artifact and its trusted producer's signed predicate."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zipfile


class VerificationError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise VerificationError(message)


def gh(*arguments):
    try:
        return subprocess.run(["gh", *arguments], check=True, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE).stdout
    except (OSError, subprocess.CalledProcessError) as error:
        raise VerificationError("GitHub verification request failed") from error


def api(path):
    return json.loads(gh("api", "--hostname", "github.com", "--method", "GET", path))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require_safe_gh_version():
    # GHSA-wjmr-j3rp-mh2g: older releases can treat --signer-workflow as a
    # prefix, accepting a different workflow with the same initial path.
    version = gh("--version")
    match = re.match(rb"\Agh version ([0-9]+)\.([0-9]+)\.([0-9]+) \([^\r\n]*\)(?:\r?\n|$)", version)
    require(match is not None and tuple(map(int, match.groups())) >= (2, 102, 0),
            "GitHub CLI 2.102.0 or newer is required for signer verification")


def verify(args):
    output = Path(args.output_dir)
    require(output.is_dir(), "Output directory is missing")
    for name in ("bundle", "verified-attestation.json", "artifact-record.json"):
        (output / name).unlink(missing_ok=True)
    require(re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", args.repo) is not None,
            "Invalid repository")
    for field in ("repository_id", "run", "attempt", "artifact", "workflow_id"):
        require(re.fullmatch(r"[1-9][0-9]*", getattr(args, field)) is not None,
                f"Invalid {field}")
    for field in ("source_sha", "signer_digest"):
        require(re.fullmatch(r"[0-9a-f]{40}", getattr(args, field)) is not None,
                f"Invalid {field}")
    require(args.signer_workflow.startswith(args.repo + "/.github/workflows/"),
            "Signer workflow must belong to the expected repository")
    require(args.bundle_path and not args.bundle_path.startswith("/") and "\\" not in args.bundle_path
            and all(part not in ("", ".", "..") for part in args.bundle_path.split("/")),
            "Invalid bundle path")
    require_safe_gh_version()
    root = f"repos/{args.repo}/actions"
    repository = api(f"repos/{args.repo}")
    require(str(repository.get("id")) == args.repository_id
            and str(repository.get("full_name", "")).casefold() == args.repo.casefold(),
            "Repository identity mismatch")
    run = api(f"{root}/runs/{args.run}/attempts/{args.attempt}")
    require(str(run.get("id")) == args.run and str(run.get("run_attempt")) == args.attempt
            and str(run.get("workflow_id")) == args.workflow_id
            and run.get("status") == "completed" and run.get("conclusion") == "success",
            "Producer workflow attempt is not the expected successful attempt")
    require(isinstance(run.get("head_sha"), str) and re.fullmatch(r"[0-9a-f]{40}", run["head_sha"]),
            "Producer workflow revision is unavailable")
    artifact = api(f"{root}/artifacts/{args.artifact}")
    require(str(artifact.get("id")) == args.artifact and not artifact.get("expired", True)
            and str(artifact.get("workflow_run", {}).get("id")) == args.run,
            "Artifact does not belong to the expected run")
    archive_digest = artifact.get("digest")
    require(isinstance(archive_digest, str) and re.fullmatch(r"sha256:[0-9a-f]{64}", archive_digest),
            "Artifact archive digest is unavailable")
    archive = gh("api", "--hostname", "github.com", "--method", "GET", f"{root}/artifacts/{args.artifact}/zip")
    require("sha256:" + digest(archive) == archive_digest, "Artifact archive digest mismatch")
    with tempfile.TemporaryDirectory(prefix="repo-init-artifact-") as directory:
        archive_path = Path(directory) / "artifact.zip"
        archive_path.write_bytes(archive)
        with zipfile.ZipFile(archive_path) as package:
            entries = [entry for entry in package.infolist() if entry.filename == args.bundle_path]
            require(len(entries) == 1 and not entries[0].is_dir(), "Missing or ambiguous bundle")
            bundle = package.read(entries[0])
        bundle_path = Path(directory) / "bundle"
        bundle_path.write_bytes(bundle)
        result = json.loads(gh("attestation", "verify", str(bundle_path), "--repo", args.repo,
                               "--hostname", "github.com",
                               "--signer-workflow", args.signer_workflow,
                               "--signer-digest", args.signer_digest,
                               "--predicate-type", args.predicate_type, "--format", "json"))
        require(isinstance(result, list) and result, "No verified attestation")
        expected = {"repository": args.repo, "repository_id": args.repository_id,
                    "producer_workflow_id": args.workflow_id,
                    "producer_run_id": args.run, "producer_attempt": args.attempt,
                    "source_sha": args.source_sha, "artifact_id": args.artifact,
                    "archive_sha256": archive_digest}
        matches = []
        for entry in result:
            verified = entry.get("verificationResult", {})
            certificate = verified.get("signature", {}).get("certificate", {})
            statement = verified.get("statement", {})
            predicate = statement.get("predicate", {})
            subjects = statement.get("subject", [])
            if (certificate.get("runInvocationURI") == f"https://github.com/{args.repo}/actions/runs/{args.run}/attempts/{args.attempt}"
                    and certificate.get("sourceRepositoryIdentifier") == args.repository_id
                    and certificate.get("sourceRepositoryURI", "").casefold() == f"https://github.com/{args.repo}".casefold()
                    and certificate.get("sourceRepositoryDigest") == run["head_sha"]
                    and isinstance(subjects, list)
                    and any(isinstance(subject, dict) and isinstance(subject.get("digest"), dict)
                            and subject["digest"].get("sha256") == digest(bundle) for subject in subjects)
                    and statement.get("predicateType") == args.predicate_type and isinstance(predicate, dict)
                    and all(predicate.get(key) == value for key, value in expected.items())):
                matches.append(entry)
        require(len(matches) == 1, "Missing or ambiguous trusted per-attempt predicate in CLI results")
        # The verified result is emitted for an independent authorization owner.
        (output / "bundle").write_bytes(bundle)
        (output / "verified-attestation.json").write_text(json.dumps(matches[0], sort_keys=True) + "\n", encoding="utf-8")
        (output / "artifact-record.json").write_text(json.dumps({**expected, "bundle_sha256": digest(bundle)}, sort_keys=True) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("repo", "repository-id", "run", "attempt", "artifact", "workflow-id", "source-sha", "signer-workflow", "signer-digest", "predicate-type", "bundle-path", "output-dir"):
        parser.add_argument("--" + option, required=True)
    args = parser.parse_args()
    try:
        verify(args)
    except (VerificationError, OSError, ValueError, TypeError, zipfile.BadZipFile, KeyError) as error:
        print(f"Artifact verification blocked: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
