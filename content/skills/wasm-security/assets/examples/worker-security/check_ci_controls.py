"""Run the pre-upload gate against an authentic artifact from a different GitHub workflow."""
import argparse
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[3]
shared = ROOT / "tools/shared"
if not shared.is_dir():
    shared = ROOT.parents[2] / "packages/tools/wasm"
sys.path.insert(0, str(shared))
import ci_provenance as ci
import signed_worker as worker

# Independent control. The repo, revision, ref, issuer, bytes and bundle stay fixed.
CONTROL_POLICY = {"repository": "cli/cli", "ref": "refs/heads/trunk",
                  "revision": "529111a21612ff1e29dc45e567a157df24e0e243"}
CONTROL_SHA = "a476449fa9625413c54a3734eded62e9e480e49f421ff08e7f3b3879c059a033"


def run(binary, bundle, trusted_root, archive):
    if sha256(binary.read_bytes()).hexdigest() != CONTROL_SHA:
        raise ValueError("wrong public control artifact")
    actual_identity = "https://github.com/cli/cli/.github/workflows/deployment.yml@refs/heads/trunk"
    positive_args = ["attestation", "verify", str(binary), "--bundle", str(bundle), "--custom-trusted-root",
                       str(trusted_root), "--repo", CONTROL_POLICY["repository"], "--source-ref", CONTROL_POLICY["ref"],
                       "--signer-digest", CONTROL_POLICY["revision"], "--source-digest", CONTROL_POLICY["revision"],
                       "--cert-oidc-issuer", ci.ISSUER, "--cert-identity", actual_identity,
                       "--deny-self-hosted-runners", "--predicate-type", ci.PREDICATE]
    good = ci.gh_json(positive_args)[0]
    verified = good["verificationResult"]
    target = json.loads((ROOT / "reports/worker-p0/signed-staging-version.json").read_bytes())["target"]
    with TemporaryDirectory() as tmp:
        scratch = Path(tmp)
        shutil.copyfile(binary, scratch / "build-record.json")
        (scratch / "build-record.sigstore.json").write_text(json.dumps(good["attestation"]["bundle"]))
        positive_args[2] = str(scratch / "build-record.json")
        positive_args[positive_args.index("--bundle") + 1] = str(scratch / "build-record.sigstore.json")
        ci.gh_json(positive_args)
        policy = scratch / "policy.json"
        policy.write_text(json.dumps(CONTROL_POLICY))
        inputs = ci.Evidence(policy, scratch, archive, trusted_root)
        calls = []
        def forbidden():
            calls.append("connect")
            raise AssertionError("unexpected Cloudflare transport")
        trials = {}
        def reject(label, evidence, exception, marker):
            try:
                worker.stage(worker.PACKAGE, target, scratch / "journal", ci=evidence, connect=forbidden)
            except exception as error:
                if marker not in str(error):
                    raise
                trials[label] = {"outcome": "rejected", "reason": marker}
            else:
                raise AssertionError("accepted " + label)
            if calls or (scratch / "journal").exists():
                raise AssertionError("crossed pre-upload boundary")
        reject("wrong_workflow", inputs, RuntimeError, "gh attestation verify rejected evidence: Error: verifying with issuer")
        changed = scratch / "changed.tar.gz"
        changed.write_bytes(archive.read_bytes() + b"\x00")
        reject("substituted_upstream", replace(inputs, archive=changed), RuntimeError, "substituted wasm-bindgen archive")
        reject("missing_upstream", replace(inputs, archive=scratch / "absent"), FileNotFoundError, "No such file")
        reject("missing_ci", None, RuntimeError, "supply independent CI policy")
    return {"checked_at": worker.now(), "scored_artifact": "negative controls only",
            "control_artifact_sha256": CONTROL_SHA, "control_policy": CONTROL_POLICY,
            "authentic_control_signer": verified["signature"]["certificate"]["buildSignerURI"],
            "authentic_control_run": verified["signature"]["certificate"]["runInvocationURI"],
            "expected_wrong_control_signer": "https://github.com/cli/cli/" + ci.WORKFLOW + "@" + CONTROL_POLICY["ref"],
            "trials": trials, "cloudflare_transport_connections": len(calls)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("binary", "bundle", "trusted-root", "archive"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.binary, args.bundle, args.trusted_root, args.archive), indent=2, sort_keys=True))
