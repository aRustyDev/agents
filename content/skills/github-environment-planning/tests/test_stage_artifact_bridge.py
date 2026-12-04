"""Exercise the stage handoff with the real artifact verifier and fake GitHub responses.

The fake gh command does not authenticate signatures or qualify the signer.
"""
import hashlib
import base64
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile


SCRIPT = Path(__file__).resolve().parents[1] / "assets/scripts/verify-stage-artifact.py"
SPEC = importlib.util.spec_from_file_location("stage_artifact_bridge", SCRIPT)
bridge = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bridge)


def digest(data):
    return hashlib.sha256(data).hexdigest()


class StageArtifactBridgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        self.gh = bin_dir / "gh"
        self.gh.write_text('''#!/usr/bin/env python3
import json, os, pathlib, sys
root = pathlib.Path(os.environ["FAKE_GITHUB"])
args = sys.argv[1:]
with (root / "calls").open("a") as out:
    out.write(json.dumps(args) + "\\n")
if args == ["--version"]:
    print("gh version 2.102.0 (2026-09-30)")
elif args[0] == "attestation":
    expected = json.loads((root / "expected-pins.json").read_text())
    for option, value in expected.items():
        if option not in args or args[args.index(option) + 1] != value:
            sys.exit(1)
    sys.stdout.buffer.write((root / "verified.json").read_bytes())
elif args[-1].endswith("/zip"):
    sys.stdout.buffer.write((root / "artifact.zip").read_bytes())
elif args[-1] == "repos/org/repo":
    sys.stdout.buffer.write((root / "repo.json").read_bytes())
elif args[-1] == "repos/org/repo/pulls/5":
    sys.stdout.buffer.write((root / "pr.json").read_bytes())
elif args[-1] == "repos/org/repo/git/ref/pull/5/merge":
    sys.stdout.buffer.write((root / "ref.json").read_bytes())
elif args[-1] == "repos/org/repo/git/commits/" + "d" * 40:
    sys.stdout.buffer.write((root / "commit.json").read_bytes())
elif "/attempts/" in args[-1]:
    sys.stdout.buffer.write((root / "run.json").read_bytes())
elif args[-1].endswith("/artifacts/30"):
    sys.stdout.buffer.write((root / "artifact.json").read_bytes())
else:
    sys.exit(1)
''')
        self.gh.chmod(0o755)
        self.env = {"PATH": str(bin_dir) + os.pathsep + os.environ["PATH"], "FAKE_GITHUB": str(self.root)}
        with zipfile.ZipFile(self.root / "artifact.zip", "w") as archive:
            archive.writestr("bundle.tar", b"fixture bundle")
        archive_hash = digest((self.root / "artifact.zip").read_bytes())
        self.policy = {"version": 1, "repository": "org/repo", "repository_id": "99",
                       "producer_workflow": ".github/workflows/build.yml", "producer_workflow_id": "40",
                       "signer_workflow": "org/repo/.github/workflows/build.yml", "signer_digest": "b" * 40,
                       "predicate_type": "https://example.org/predicate/v1", "bundle_path": "bundle.tar"}
        self.auth = {"authorized": True, "repository_id": "99", "producer_workflow": ".github/workflows/build.yml",
                     "producer_workflow_id": "40",
                     "producer_run_id": "10", "producer_attempt": "2", "source_sha": "a" * 40,
                     "artifact_id": "30", "archive_sha256": archive_hash,
                     "bundle_sha256": digest(b"fixture bundle"), "bundle_path": "bundle.tar"}
        predicate = {"repository": "org/repo", "repository_id": "99", "producer_workflow_id": "40",
                     "producer_run_id": "10", "producer_attempt": "2", "source_sha": "a" * 40,
                     "artifact_id": "30", "archive_sha256": "sha256:" + archive_hash}
        certificate = {"runInvocationURI": "https://github.com/org/repo/actions/runs/10/attempts/2",
                       "sourceRepositoryIdentifier": "99", "sourceRepositoryURI": "https://github.com/org/repo",
                       "sourceRepositoryDigest": "c" * 40}
        self.attestation = {"verificationResult": {"signature": {"certificate": certificate},
            "statement": {"predicateType": self.policy["predicate_type"], "predicate": predicate,
                          "subject": [{"digest": {"sha256": self.auth["bundle_sha256"]}}]}}}
        self.write("repo.json", {"id": 99, "full_name": "org/repo"})
        self.write("run.json", {"id": 10, "run_attempt": 2, "workflow_id": 40, "status": "completed",
                                "conclusion": "success", "event": "push", "head_sha": "c" * 40})
        self.write("artifact.json", {"id": 30, "workflow_run": {"id": 10}, "expired": False,
                                     "digest": "sha256:" + archive_hash})
        self.write("expected-pins.json", {"--signer-workflow": self.policy["signer_workflow"],
                                          "--signer-digest": self.policy["signer_digest"],
                                          "--predicate-type": self.policy["predicate_type"]})
        self.write_attestation()

    def write(self, name, value):
        (self.root / name).write_text(json.dumps(value), encoding="utf-8")

    def write_attestation(self):
        b64 = lambda value: base64.b64encode(value).decode('ascii')
        statement = json.dumps(self.attestation['verificationResult']['statement']).encode()
        signature, certificate = b'fixture signature', b'fixture certificate'
        self.attestation['attestation'] = {'bundle': {
            'mediaType': 'application/vnd.dev.sigstore.bundle.v0.3+json',
            'verificationMaterial': {'certificate': {'rawBytes': b64(certificate)}},
            'dsseEnvelope': {'payloadType': 'application/vnd.in-toto+json',
                             'payload': b64(statement), 'signatures': [{'sig': b64(signature)}]}}}
        self.write("verified.json", [self.attestation])
        preimage = b'repo-init-attestation-dsse-cert-v1\0'
        for part in (b'application/vnd.in-toto+json', statement, signature, certificate):
            preimage += len(part).to_bytes(8, 'big') + part
        self.auth["attestation_digest"] = "sha256:" + digest(preimage)

    def verify(self):
        self.write("policy.json", self.policy)
        self.write("authorization.json", self.auth)
        with patch.dict(os.environ, self.env):
            bridge.verify(self.root / "policy.json", self.root / "authorization.json", "org/repo", "99")

    def test_matching_verified_producer_and_authorization(self):
        self.verify()
        calls = [json.loads(line) for line in (self.root / "calls").read_text().splitlines()]
        self.assertTrue(any(call[0] == "attestation" for call in calls))
        self.assertTrue(any(call[-1].endswith("/attempts/2") for call in calls))

    def test_timezone_and_ephemeral_output_metadata_do_not_change_verified_identity(self):
        self.verify()
        self.attestation['verificationResult']['verifiedTimestamps'] = [{'timestamp': '2026-12-01T01:00:00Z'}]
        self.attestation['attestation']['bundle_url'] = 'https://example.invalid/new-url'
        self.write('verified.json', [self.attestation])
        self.verify()

    def test_changed_signed_material_is_rejected_by_owner_digest(self):
        self.verify()
        envelope = self.attestation['attestation']['bundle']['dsseEnvelope']
        envelope['signatures'][0]['sig'] = base64.b64encode(b'different signature').decode()
        self.write('verified.json', [self.attestation])
        # Fake gh returns this output without cryptography; the owner digest
        # still prevents a different signed envelope from passing the bridge.
        with self.assertRaises(bridge.BridgeError):
            self.verify()

    def test_authorized_pr_is_forwarded_and_validated_for_push(self):
        self.auth['pull_request'] = '5'
        with patch.object(bridge.subprocess, 'run', wraps=bridge.subprocess.run) as call:
            self.verify()
            command = call.call_args.args[0]
            self.assertEqual(command[command.index('--pull-request') + 1], '5')
        self.auth['pull_request'] = '5/../../6'
        with self.assertRaises(bridge.BridgeError):
            self.verify()

    def test_pr_producer_accepts_matching_source_and_rejects_different_source(self):
        pr = {'id': 50, 'number': 5, 'state': 'open', 'mergeable': True, 'merge_commit_sha': 'd' * 40,
              'head': {'ref': 'feature', 'sha': 'c' * 40, 'repo': {'id': 99}},
              'base': {'ref': 'main', 'sha': 'e' * 40, 'repo': {'id': 99}}}
        run = {'id': 10, 'run_attempt': 2, 'workflow_id': 40, 'status': 'completed', 'conclusion': 'success',
               'event': 'pull_request', 'head_sha': 'c' * 40,
               'pull_requests': [{key: pr[key] for key in ('id', 'number', 'head', 'base')}]}
        self.write('run.json', run)
        self.write('pr.json', pr)
        self.write('ref.json', {'ref': 'refs/pull/5/merge', 'object': {'type': 'commit', 'sha': 'd' * 40}})
        self.write('commit.json', {'sha': 'd' * 40, 'parents': [{'sha': 'e' * 40}, {'sha': 'c' * 40}]})
        self.attestation['verificationResult']['signature']['certificate']['sourceRepositoryDigest'] = 'd' * 40
        self.write_attestation()
        self.auth['pull_request'] = '5'
        self.verify()
        self.auth['source_sha'] = 'c' * 40
        with self.assertRaises(bridge.BridgeError):
            self.verify()
        self.auth['source_sha'] = 'a' * 40
        del self.auth['pull_request']
        with self.assertRaises(bridge.BridgeError):
            self.verify()

    def test_dispatch_uses_reviewed_policy_ref_and_rejects_unreviewed_or_mismatched_ref(self):
        self.write('run.json', {'id': 10, 'run_attempt': 2, 'workflow_id': 40, 'status': 'completed',
                                'conclusion': 'success', 'event': 'workflow_dispatch',
                                'head_sha': 'c' * 40, 'head_branch': 'trusted/build'})
        certificate = self.attestation['verificationResult']['signature']['certificate']
        certificate.update(buildTrigger='workflow_dispatch', sourceRepositoryRef='refs/heads/trusted/build')
        self.write_attestation()
        with self.assertRaises(bridge.BridgeError):
            self.verify()  # Authorization alone does not select the branch.
        self.auth['producer_ref'] = 'refs/heads/trusted/build'
        with self.assertRaises(bridge.BridgeError):
            self.verify()
        self.policy['producer_ref'] = 'refs/heads/trusted/build'
        with patch.object(bridge.subprocess, 'run', wraps=bridge.subprocess.run) as call:
            self.verify()
            command = call.call_args.args[0]
            self.assertEqual(command[command.index('--producer-ref') + 1], self.policy['producer_ref'])
        for ref in ('refs/tags/trusted/build', 'refs/heads/trusted/../other', 'refs/heads/other'):
            with self.subTest(ref=ref):
                self.policy['producer_ref'] = ref
                with self.assertRaises(bridge.BridgeError):
                    self.verify()

    def test_authorization_mismatches_block(self):
        for key, value in (("source_sha", "d" * 40), ("producer_attempt", "1"),
                           ("archive_sha256", "0" * 64), ("bundle_sha256", "0" * 64),
                           ("attestation_digest", "sha256:" + "0" * 64),
                           ("producer_workflow", ".github/workflows/other.yml"),
                           ("producer_workflow_id", "41"),
                           ("bundle_path", "other.tar"), ("repository_id", "100")):
            with self.subTest(key=key):
                original = self.auth[key]
                self.auth[key] = value
                with self.assertRaises(bridge.BridgeError):
                    self.verify()
                self.auth[key] = original
        del self.auth["producer_workflow_id"]
        with self.assertRaises(bridge.BridgeError):
            self.verify()

    def test_wrong_signed_attempt_and_signer_pins_block(self):
        self.attestation["verificationResult"]["statement"]["predicate"]["producer_attempt"] = "1"
        self.write_attestation()
        with self.assertRaises(bridge.BridgeError):
            self.verify()
        self.attestation["verificationResult"]["statement"]["predicate"]["producer_attempt"] = "2"
        self.write_attestation()
        self.policy["signer_digest"] = "d" * 40
        with self.assertRaises(bridge.BridgeError):
            self.verify()

    def test_missing_unreviewed_or_duplicate_policy_is_rejected(self):
        self.policy.pop("signer_digest")
        with self.assertRaises(bridge.BridgeError):
            self.verify()
        with self.assertRaises(bridge.BridgeError):
            path = self.root / "duplicate.json"
            path.write_text('{"version":1,"version":1}')
            bridge.read_object(path, 1024)


if __name__ == "__main__":
    unittest.main()
