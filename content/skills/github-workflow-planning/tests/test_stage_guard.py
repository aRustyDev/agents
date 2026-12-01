import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile


ASSETS = Path(__file__).resolve().parents[1] / "assets" / "stage"
GUARD = ASSETS / ".github" / "scripts" / "repo-init-stage.py"


class StageGuardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.request = self.root / "request"
        self.request.write_text("request-1")
        self.output = self.root / "authorization.json"
        self.result = self.root / "adapter-result.json"
        self.adapter = self.root / "adapter"
        self.adapter.write_text("#!/bin/sh\ncat '" + str(self.result) + "'\n")
        self.adapter.chmod(0o755)
        self.bundle = self.root / "bundle.zip"
        with zipfile.ZipFile(self.bundle, "w") as archive:
            archive.writestr("build-bundle.tar", b"immutable bundle")
        inventory = [{"name": "release.tar", "size": 16, "sha256": hashlib.sha256(b"immutable bundle").hexdigest()}]
        inventory_digest = "sha256:" + hashlib.sha256(json.dumps(
            inventory, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        self.record = {
            "authorized": True, "identity_schema": "repo-init-stage/v1", "repository_id": "1", "pull_request": "10",
            "mode": "candidate", "source_sha": "a" * 40, "artifact_id": "20",
            "base_repository_id": "1", "head_repository_id": "1",
            "base_ref": "refs/heads/main", "head_ref": "refs/heads/release/1.2.3",
            "final_head_sha": "a" * 40, "release_version": "v1.2.3",
            "archive_sha256": hashlib.sha256(self.bundle.read_bytes()).hexdigest(),
            "producer_workflow": ".github/workflows/build.yml", "producer_workflow_id": "40",
            "producer_check_run_id": "41", "producer_run_id": "30",
            "producer_attempt": "2", "target": "stage", "attestation_digest": "sha256:" + "b" * 64,
            "bundle_path": "build-bundle.tar", "bundle_sha256": hashlib.sha256(b"immutable bundle").hexdigest(),
            "release_packages": ["example"], "asset_inventory": inventory, "inventory_digest": inventory_digest,
        }
        self.write_record()

    def write_record(self):
        self.result.write_text(json.dumps(self.record))

    def run_guard(self, *args):
        return subprocess.run([sys.executable, str(GUARD), *args], text=True, capture_output=True)

    def authorize(self, *additional):
        return self.run_guard("authorize", "--adapter", str(self.adapter), "--request", str(self.request),
                              "--repository-id", "1", "--output", str(self.output), *additional)

    def test_rechecks_current_authorization_and_detects_superseded_head(self):
        self.assertEqual(self.authorize().returncode, 0)
        previous = self.root / "previous.json"
        previous.write_text(self.output.read_text())
        self.assertEqual(self.authorize("--previous", str(previous)).returncode, 0)
        self.record["source_sha"] = "c" * 40
        self.record["final_head_sha"] = "c" * 40
        self.write_record()
        result = self.authorize("--previous", str(previous))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("changed while queued", result.stderr)

    def test_full_release_identity_must_remain_unchanged(self):
        self.assertEqual(self.authorize().returncode, 0)
        previous = self.root / "previous.json"
        previous.write_text(self.output.read_text())
        mutations = {
            "head_ref": "refs/heads/other", "base_ref": "refs/heads/stable",
            "release_version": "v1.2.4", "producer_check_run_id": "42",
            "producer_workflow_id": "99", "release_packages": ["other"],
        }
        for key, value in mutations.items():
            with self.subTest(field=key):
                old = self.record[key]
                self.record[key] = value
                self.write_record()
                result = self.authorize("--previous", str(previous))
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("changed while queued", result.stderr)
                self.record[key] = old
        old_assets = self.record["asset_inventory"]
        old_digest = self.record["inventory_digest"]
        self.record["asset_inventory"] = [{"name": "replacement.tar", "size": 1, "sha256": "e" * 64}]
        self.record["inventory_digest"] = "sha256:" + hashlib.sha256(json.dumps(
            self.record["asset_inventory"], ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        self.write_record()
        result = self.authorize("--previous", str(previous))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("changed while queued", result.stderr)
        self.record["asset_inventory"] = old_assets
        self.record["inventory_digest"] = old_digest
        self.write_record()

    def test_missing_or_forged_full_release_identity_is_denied(self):
        for key in ("base_repository_id", "head_repository_id", "base_ref", "head_ref",
                    "final_head_sha", "release_version", "producer_workflow_id",
                    "producer_check_run_id", "release_packages", "asset_inventory"):
            with self.subTest(missing=key):
                value = self.record.pop(key)
                self.write_record()
                self.assertNotEqual(self.authorize().returncode, 0)
                self.record[key] = value
        for key, value in (("head_repository_id", "2"), ("source_sha", "e" * 40),
                           ("head_ref", "refs/heads/../forged"), ("release_version", "v01.2.3"),
                           ("producer_check_run_id", "0"), ("release_packages", ["z", "a"]),
                           ("inventory_digest", "sha256:" + "a" * 64),
                           ("asset_inventory", [{"name": "x", "size": True, "sha256": "f" * 64}])):
            with self.subTest(field=key):
                old = self.record[key]
                self.record[key] = value
                self.write_record()
                self.assertNotEqual(self.authorize().returncode, 0)
                self.record[key] = old
        self.record["unrecognized_identity"] = "ignored"
        self.write_record()
        self.assertNotEqual(self.authorize().returncode, 0)

    def test_squash_requires_push_notes_and_exact_identity(self):
        self.record.update(mode="squash", source_sha="f" * 40, triggering_push_sha="e" * 40,
                           triggering_push_before_sha="b" * 40, triggering_push_run_id="44", triggering_push_attempt="1",
                           release_notes_digest="sha256:" + "d" * 64)
        self.write_record()
        self.assertEqual(self.authorize().returncode, 0)
        previous = self.root / "previous.json"
        previous.write_text(self.output.read_text())
        for key in ("triggering_push_run_id", "triggering_push_attempt", "triggering_push_before_sha",
                    "triggering_push_sha", "release_notes_digest"):
            old = self.record.pop(key)
            self.write_record()
            self.assertNotEqual(self.authorize().returncode, 0)
            self.record[key] = old
        self.record["triggering_push_sha"] = "c" * 40
        self.write_record()
        result = self.authorize("--previous", str(previous))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("changed while queued", result.stderr)

    def test_denial_missing_adapter_and_wrong_repository_block(self):
        self.record["authorized"] = False
        self.write_record()
        self.assertNotEqual(self.authorize().returncode, 0)
        self.record["authorized"] = True
        self.record["repository_id"] = "2"
        self.write_record()
        self.assertNotEqual(self.authorize().returncode, 0)
        self.adapter.unlink()
        self.assertNotEqual(self.authorize().returncode, 0)

    def test_wrong_attempt_artifact_and_attestation_block(self):
        self.assertEqual(self.authorize().returncode, 0)
        previous = self.root / "previous.json"
        previous.write_text(self.output.read_text())
        for field in ("producer_attempt", "artifact_id", "attestation_digest"):
            old = self.record[field]
            self.record[field] = "sha256:" + "c" * 64 if field == "attestation_digest" else "99"
            self.write_record()
            self.assertNotEqual(self.authorize("--previous", str(previous)).returncode, 0, field)
            self.record[field] = old

    def test_archive_bytes_must_match_signed_digest(self):
        self.assertEqual(self.authorize().returncode, 0)
        args = ("verify-archive", "--authorization", str(self.output), "--archive", str(self.bundle),
                "--bundle-output", str(self.root / "verified-bundle"))
        self.assertEqual(self.run_guard(*args).returncode, 0)
        self.bundle.write_bytes(b"substituted archive")
        self.assertNotEqual(self.run_guard(*args).returncode, 0)

    def test_bundle_subject_is_checked_separately_from_archive_digest(self):
        self.record["bundle_sha256"] = "d" * 64
        self.write_record()
        self.assertEqual(self.authorize().returncode, 0)
        result = self.run_guard("verify-archive", "--authorization", str(self.output), "--archive", str(self.bundle),
                                "--bundle-output", str(self.root / "verified-bundle"))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("attestation subject", result.stderr)
        self.assertFalse((self.root / "verified-bundle").exists())

    def test_adapter_response_is_not_trusted_when_identity_missing(self):
        del self.record["producer_attempt"]
        self.write_record()
        self.assertNotEqual(self.authorize().returncode, 0)

    def test_workflow_holds_shared_queue_through_evidence(self):
        workflow = (ASSETS / ".github" / "workflows" / "repo-init-stage.yml").read_text()
        self.assertIn("group: deploy-stage\n      queue: max\n      cancel-in-progress: false", workflow)
        self.assertLess(workflow.index("--previous \"$RUNNER_TEMP/stage-previous.json\""),
                        workflow.index(".github/repo-init-stage/deploy "))
        self.assertLess(workflow.index(".github/repo-init-stage/deploy "),
                        workflow.index(".github/repo-init-stage/integrate "))
        self.assertLess(workflow.index(".github/repo-init-stage/verify-serving "),
                        workflow.index(".github/repo-init-stage/record-evidence "))


if __name__ == "__main__":
    unittest.main()
