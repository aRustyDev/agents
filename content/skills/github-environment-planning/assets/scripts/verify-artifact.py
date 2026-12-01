#!/usr/bin/env python3
"""Verify one GitHub artifact and its trusted producer's signed predicate."""
import argparse
import base64
import binascii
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


def attestation_identity(entry):
    """Identify a verified GitHub Sigstore v0.3 DSSE envelope and signing certificate.

    The CLI must already have verified this exact bundle. This function only
    derives a stable identity; it does not itself verify a signature.
    """
    def decode(value):
        require(isinstance(value, str) and 0 < len(value) <= 8 * 1024 * 1024,
                "Invalid attestation encoding")
        try:
            raw = base64.b64decode(value, validate=True)
        except (ValueError, binascii.Error) as error:
            raise VerificationError("Invalid attestation encoding") from error
        require(raw and base64.b64encode(raw).decode("ascii") == value,
                "Noncanonical attestation encoding")
        return raw

    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, "Duplicate signed statement key")
            result[key] = value
        return result

    attestation = entry.get("attestation")
    require(isinstance(attestation, dict) and isinstance(attestation.get("bundle"), dict),
            "Verified attestation bundle missing")
    signed_bundle = attestation["bundle"]
    require(signed_bundle.get("mediaType") == "application/vnd.dev.sigstore.bundle.v0.3+json",
            "Unsupported verified bundle format")
    envelope = signed_bundle.get("dsseEnvelope")
    material = signed_bundle.get("verificationMaterial")
    require(isinstance(envelope, dict) and set(envelope) == {"payloadType", "payload", "signatures"}
            and isinstance(material, dict) and "x509CertificateChain" not in material
            and isinstance(material.get("certificate"), dict)
            and set(material["certificate"]) == {"rawBytes"}, "Missing or ambiguous envelope or certificate")
    require(envelope.get("payloadType") == "application/vnd.in-toto+json",
            "Unsupported signed payload type")
    signatures = envelope.get("signatures")
    require(isinstance(signatures, list) and len(signatures) == 1 and isinstance(signatures[0], dict)
            and set(signatures[0]).issubset({"sig", "keyid"}) and signatures[0].get("keyid", "") == "",
            "Missing or ambiguous signed envelope signature")
    payload = decode(envelope.get("payload"))
    signature = decode(signatures[0].get("sig"))
    certificate = decode(material["certificate"].get("rawBytes"))
    try:
        statement = json.loads(payload, object_pairs_hook=unique,
                               parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))
        verified = entry["verificationResult"]["statement"]
        canonical = lambda value: json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
        require(isinstance(statement, dict) and canonical(statement) == canonical(verified),
                "Verified statement differs from signed payload")
    except (ValueError, TypeError, KeyError, UnicodeDecodeError) as error:
        raise VerificationError("Invalid signed statement") from error
    result = hashlib.sha256()
    result.update(b"repo-init-attestation-dsse-cert-v1\0")
    for part in (envelope["payloadType"].encode("ascii"), payload, signature, certificate):
        result.update(len(part).to_bytes(8, "big"))
        result.update(part)
    return {"scheme": "dsse-cert-sha256-v1", "digest": "sha256:" + result.hexdigest()}


def require_safe_gh_version():
    # GHSA-wjmr-j3rp-mh2g: older releases can treat --signer-workflow as a
    # prefix, accepting a different workflow with the same initial path.
    version = gh("--version")
    match = re.match(rb"\Agh version ([0-9]+)\.([0-9]+)\.([0-9]+) \([^\r\n]*\)(?:\r?\n|$)", version)
    require(match is not None and tuple(map(int, match.groups())) >= (2, 102, 0),
            "GitHub CLI 2.102.0 or newer is required for signer verification")


def valid_branch_ref(ref):
    if not isinstance(ref, str) or re.fullmatch(r"refs/heads/[A-Za-z0-9._/-]+", ref) is None:
        return False
    suffix = ref.removeprefix("refs/heads/")
    return (not suffix.endswith(".") and ".." not in suffix and "//" not in suffix
            and all(part and not part.startswith(".") and not part.endswith(".lock")
                    for part in suffix.split("/")))


def workflow_source(args, run):
    """Resolve the current GitHub workflow source; superseded PRs are unsupported."""
    event = run.get("event")
    pr_number = getattr(args, "pull_request", None)
    require(pr_number is None or (isinstance(pr_number, str)
            and re.fullmatch(r"[1-9][0-9]*", pr_number)), "Invalid authorized PR number")
    producer_ref = getattr(args, "producer_ref", None)
    if event == "workflow_dispatch":
        require(valid_branch_ref(producer_ref), "An independently reviewed dispatch branch ref is required")
        require(run.get("head_branch") == producer_ref.removeprefix("refs/heads/"),
                "Dispatch run branch mismatch")
        return run["head_sha"]
    require(producer_ref is None, "Dispatch branch ref supplied for another producer event")
    if event == "push":
        return run["head_sha"]
    require(event == "pull_request", "Unsupported producer event")
    require(isinstance(pr_number, str) and re.fullmatch(r"[1-9][0-9]*", pr_number),
            "An independently authorized PR number is required")
    associations = run.get("pull_requests")
    require(isinstance(associations, list) and len(associations) == 1
            and isinstance(associations[0], dict)
            and str(associations[0].get("number")) == pr_number,
            "Producer PR association is missing or ambiguous")
    associated = associations[0]
    root = f"repos/{args.repo}"
    pr = api(f"{root}/pulls/{pr_number}")
    require(isinstance(pr, dict) and str(pr.get("number")) == pr_number
            and pr.get("state") == "open" and pr.get("mergeable") is True
            and str(pr.get("id")) == str(associated.get("id"))
            and pr.get("id") is not None,
            "Current PR is unavailable, changed, or not mergeable")
    for side in ("head", "base"):
        current = pr.get(side)
        prior = associated.get(side)
        require(isinstance(current, dict) and isinstance(prior, dict)
                and isinstance(current.get("repo"), dict) and isinstance(prior.get("repo"), dict)
                and str(current["repo"].get("id")) == str(prior["repo"].get("id"))
                and current["repo"].get("id") is not None
                and isinstance(current.get("sha"), str)
                and re.fullmatch(r"[0-9a-f]{40}", current["sha"])
                and current["sha"] == prior.get("sha")
                and isinstance(current.get("ref"), str) and current["ref"] == prior.get("ref"),
                "Current PR head or base differs from producer association")
    require(str(pr["base"]["repo"]["id"]) == args.repository_id
            and pr["head"]["sha"] == run["head_sha"], "Producer PR repository or head mismatch")
    merge = pr.get("merge_commit_sha")
    require(isinstance(merge, str) and re.fullmatch(r"[0-9a-f]{40}", merge),
            "Current PR merge commit is unavailable")
    ref = api(f"{root}/git/ref/pull/{pr_number}/merge")
    require(isinstance(ref, dict) and isinstance(ref.get("object"), dict)
            and ref.get("ref") == f"refs/pull/{pr_number}/merge"
            and ref.get("object", {}).get("type") == "commit"
            and ref.get("object", {}).get("sha") == merge, "Current PR merge ref mismatch")
    commit = api(f"{root}/git/commits/{merge}")
    require(isinstance(commit, dict), "Current PR merge commit is unavailable")
    parents = commit.get("parents")
    require(commit.get("sha") == merge and isinstance(parents, list)
            and len(parents) == 2 and all(isinstance(parent, dict) for parent in parents)
            and [parent.get("sha") for parent in parents] == [pr["base"]["sha"], pr["head"]["sha"]],
            "Current PR merge parents mismatch")
    return merge


def verify(args):
    output = Path(args.output_dir)
    require(output.is_dir(), "Output directory is missing")
    for name in ("bundle", "verified-attestation.json", "attestation-identity.json", "artifact-record.json"):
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
    workflow_revision = workflow_source(args, run)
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
                    and certificate.get("sourceRepositoryDigest") == workflow_revision
                    and (run.get("event") != "workflow_dispatch"
                         or (certificate.get("buildTrigger") == "workflow_dispatch"
                             and certificate.get("sourceRepositoryRef") == args.producer_ref))
                    and isinstance(subjects, list)
                    and any(isinstance(subject, dict) and isinstance(subject.get("digest"), dict)
                            and subject["digest"].get("sha256") == digest(bundle) for subject in subjects)
                    and statement.get("predicateType") == args.predicate_type and isinstance(predicate, dict)
                    and all(predicate.get(key) == value for key, value in expected.items())):
                matches.append(entry)
        require(len(matches) == 1, "Missing or ambiguous trusted per-attempt predicate in CLI results")
        identity = attestation_identity(matches[0])
        # Re-read both the exact attempt and the mutable PR before emitting evidence.
        if run.get("event") == "pull_request":
            latest_run = api(f"{root}/runs/{args.run}/attempts/{args.attempt}")
            require(latest_run == run and workflow_source(args, latest_run) == workflow_revision,
                    "Producer attempt or PR changed during verification")
        # The verified result is emitted for an independent authorization owner.
        (output / "bundle").write_bytes(bundle)
        (output / "verified-attestation.json").write_text(json.dumps(matches[0], sort_keys=True) + "\n", encoding="utf-8")
        (output / "attestation-identity.json").write_text(json.dumps(identity, sort_keys=True) + "\n", encoding="utf-8")
        (output / "artifact-record.json").write_text(json.dumps({**expected, "bundle_sha256": digest(bundle)}, sort_keys=True) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("repo", "repository-id", "run", "attempt", "artifact", "workflow-id", "source-sha", "signer-workflow", "signer-digest", "predicate-type", "bundle-path", "output-dir"):
        parser.add_argument("--" + option, required=True)
    parser.add_argument("--producer-ref", help="Independently reviewed full branch ref for a workflow_dispatch producer")
    parser.add_argument("--pull-request", help="Independently authorized PR number for a pull_request producer")
    args = parser.parse_args()
    try:
        verify(args)
    except (VerificationError, OSError, ValueError, TypeError, zipfile.BadZipFile, KeyError) as error:
        print(f"Artifact verification blocked: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
