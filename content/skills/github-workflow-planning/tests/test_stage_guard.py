import hashlib
import copy
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile


ASSETS = Path(__file__).resolve().parents[1] / "assets" / "stage"
GUARD = ASSETS / ".github" / "scripts" / "repo-init-stage.py"
RECEIPT = (Path(__file__).resolve().parents[2] / "opinionated-release-flow"
           / "assets" / "release" / "receipt.py")


def import_file(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def receipt_from_authorization(record, codec):
    payload = copy.deepcopy(record)
    for field in ("authorized", "identity_schema"):
        del payload[field]
    numeric = ("repository_id", "pull_request", "base_repository_id", "head_repository_id",
               "artifact_id", "producer_workflow_id", "producer_job_id", "producer_check_run_id",
               "producer_run_id", "producer_attempt")
    if payload["mode"] == "squash":
        numeric += ("triggering_push_run_id", "triggering_push_attempt")
    for field in numeric:
        value = payload[field]
        if isinstance(value, str) and re.fullmatch(r"[1-9][0-9]*", value):
            payload[field] = int(value)
    auth_bytes = (json.dumps(record, sort_keys=True) + "\n").encode("utf-8")
    payload.update(schema=codec.SCHEMA, authorization_digest="sha256:" + hashlib.sha256(auth_bytes).hexdigest(),
                   stage_workflow=".github/workflows/stage.yml",
                   stage_workflow_id=60, stage_job_id=61, stage_check_run_id=62,
                   stage_run_id=63, stage_attempt=1, stage_controller_sha="7" * 40,
                   stage_workflow_sha="8" * 40, target_version="7",
                   target_observation_digest="sha256:" + "9" * 64,
                   serving_revision=payload["source_sha"], result="success",
                   integration_result="success", integration_evidence_digest="sha256:" + "6" * 64)
    return payload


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
            "authorized": True, "identity_schema": "repo-init-stage/v2", "repository_id": "1", "pull_request": "10",
            "mode": "candidate", "source_sha": "a" * 40, "artifact_id": "20",
            "base_repository_id": "1", "head_repository_id": "1",
            "base_ref": "refs/heads/main", "head_ref": "refs/heads/release/1.2.3",
            "final_head_sha": "a" * 40, "release_version": "v1.2.3",
            "archive_sha256": hashlib.sha256(self.bundle.read_bytes()).hexdigest(),
            "producer_workflow": ".github/workflows/build.yml", "producer_workflow_id": "40",
            "producer_job_id": "42", "producer_check_run_id": "41", "producer_run_id": "30",
            "producer_run_sha": "c" * 40, "producer_workflow_sha": "d" * 40,
            "release_notes_digest": "sha256:" + "d" * 64,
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
            "producer_workflow_id": "99", "producer_job_id": "43", "producer_run_sha": "e" * 40,
            "producer_workflow_sha": "f" * 40, "release_notes_digest": "sha256:" + "e" * 64,
            "release_packages": ["other"],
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
                    "producer_job_id", "producer_check_run_id", "producer_run_sha", "producer_workflow_sha",
                    "release_notes_digest", "release_packages", "asset_inventory"):
            with self.subTest(missing=key):
                value = self.record.pop(key)
                self.write_record()
                self.assertNotEqual(self.authorize().returncode, 0)
                self.record[key] = value
        for key, value in (("head_repository_id", "2"), ("source_sha", "e" * 40),
                           ("head_ref", "refs/heads/../forged"), ("release_version", "v01.2.3"),
                           ("producer_job_id", "0"), ("producer_job_id", str(1 << 63)),
                           ("producer_job_id", "9" * 100), ("producer_check_run_id", "0"),
                           ("producer_run_sha", "not-a-sha"), ("producer_workflow_sha", "A" * 40),
                           ("release_notes_digest", "d" * 64), ("release_packages", ["z", "a"]),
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

    def test_v1_authorization_is_not_accepted_as_v2(self):
        self.record["identity_schema"] = "repo-init-stage/v1"
        self.write_record()
        result = self.authorize()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Unsupported stage identity schema", result.stderr)

    def test_producer_revisions_are_not_assumed_to_equal_candidate_source(self):
        self.assertNotEqual(self.record["source_sha"], self.record["producer_run_sha"])
        self.assertNotEqual(self.record["producer_run_sha"], self.record["producer_workflow_sha"])
        result = self.authorize()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_candidate_and_squash_authorizations_carry_receipt_identity(self):
        codec = import_file("stage_receipt_contract", RECEIPT)
        for mode in ("candidate", "squash"):
            with self.subTest(mode=mode):
                if mode == "squash":
                    self.record.update(mode="squash", source_sha="f" * 40,
                                       triggering_push_run_id="44", triggering_push_attempt="1",
                                       triggering_push_before_sha="b" * 40, triggering_push_sha="e" * 40)
                self.write_record()
                result = self.authorize()
                self.assertEqual(result.returncode, 0, result.stderr)
                payload = receipt_from_authorization(json.loads(self.output.read_text()), codec)
                parsed = codec.parse_receipt(codec.encode_receipt(payload))
                self.assertEqual(parsed["release_notes_digest"], self.record["release_notes_digest"])
                self.assertEqual(parsed["producer_job_id"], int(self.record["producer_job_id"]))
                self.assertEqual(parsed["producer_run_sha"], self.record["producer_run_sha"])
                self.assertEqual(parsed["producer_workflow_sha"], self.record["producer_workflow_sha"])

    def test_common_authorization_and_receipt_boundaries_agree(self):
        stage = import_file("stage_authorization_contract", GUARD)
        codec = import_file("stage_receipt_contract", RECEIPT)
        cases = (
            ("release_packages", ["@scope/pkg"], True),
            ("release_packages", ["@scope/../escape"], False),
            ("release_packages", ["a/b"], False),
            ("release_packages", ["a" * 255], True),
            ("release_packages", ["a" * 256], False),
            ("release_packages", ["p%04d" % i for i in range(1001)], False),
            ("producer_workflow", ".github/workflows/.hidden.yml", True),
            ("producer_workflow", ".github/workflows/_build.yml", True),
            ("producer_workflow", ".github/workflows/-build.yaml", True),
            ("producer_workflow", ".github/workflows/" + "a" * 128 + ".yml", True),
            ("producer_workflow", ".github/workflows/" + "a" * 129 + ".yml", False),
            ("producer_workflow", ".github/workflows/../escape.yml", False),
            ("bundle_path", "dir/bundle.zip", True),
            ("bundle_path", "C:bundle.zip", False),
            ("bundle_path", "../bundle.zip", False),
            ("bundle_path", "dir/./bundle.zip", False),
            ("bundle_path", "dir//bundle.zip", False),
            ("bundle_path", "dir\\bundle.zip", False),
            ("bundle_path", "dir/\x00bundle.zip", False),
            ("bundle_path", "dir/\x85bundle.zip", False),
            ("bundle_path", "a" * 1024, True),
            ("bundle_path", "a" * 1025, False),
            ("bundle_path", "é" * 512, True),
            ("bundle_path", "é" * 513, False),
            ("bundle_path", "\ud800", False),
            ("base_ref", "refs/heads/a/b", True),
            ("base_ref", "refs/heads/a./b", False),
            ("head_ref", "refs/heads/a\N{LATIN SMALL LETTER E WITH ACUTE}", False),
            ("head_ref", "refs/heads/" + "a" * 245, False),
            ("release_version", "v" + "1" * 59 + ".0.0", True),
            ("release_version", "v" + "1" * 60 + ".0.0", False),
            ("target", "a" * 512, True),
            ("target", "a" * 513, False),
            ("target", "stage\nforeign", False),
            ("target", "stage\N{LATIN SMALL LETTER E WITH ACUTE}", False),
            ("producer_job_id", str((1 << 63) - 1), True),
            ("producer_job_id", str(1 << 63), False),
        )
        for mode in ("candidate", "squash"):
            for field, value, expected in cases:
                with self.subTest(mode=mode, field=field, value=str(value)[:40]):
                    record = copy.deepcopy(self.record)
                    if mode == "squash":
                        record.update(mode="squash", source_sha="f" * 40,
                                      triggering_push_run_id="44", triggering_push_attempt="1",
                                      triggering_push_before_sha="b" * 40, triggering_push_sha="e" * 40)
                    record[field] = value
                    try:
                        stage.validate(record)
                        stage_accepts = True
                    except (ValueError, TypeError):
                        stage_accepts = False
                    try:
                        codec.encode_receipt(receipt_from_authorization(record, codec))
                        receipt_accepts = True
                    except (codec.ReceiptError, ValueError, TypeError):
                        receipt_accepts = False
                    self.assertEqual(stage_accepts, expected)
                    self.assertEqual(receipt_accepts, expected)

    def test_asset_boundaries_match_receipt_before_stage_authorization(self):
        stage = import_file("stage_authorization_contract", GUARD)
        codec = import_file("stage_receipt_contract", RECEIPT)
        cases = (("release.tar", 0, True), ("a" * 255, (1 << 63) - 1, True),
                 ("../escape", 1, False), ("-hidden", 1, False),
                 ("a" * 256, 1, False), ("asset", 1 << 63, False),
                 ("asset", -1, False), ("asset", True, False))
        for name, size, expected in cases:
            with self.subTest(name=name[:20], size=size):
                record = copy.deepcopy(self.record)
                record["asset_inventory"] = [{"name": name, "size": size, "sha256": "f" * 64}]
                encoded = json.dumps(record["asset_inventory"], ensure_ascii=True, sort_keys=True,
                                     separators=(",", ":")).encode()
                record["inventory_digest"] = "sha256:" + hashlib.sha256(encoded).hexdigest()
                try:
                    stage.validate(record)
                    stage_accepts = True
                except (ValueError, TypeError):
                    stage_accepts = False
                try:
                    codec.encode_receipt(receipt_from_authorization(record, codec))
                    receipt_accepts = True
                except (codec.ReceiptError, ValueError, TypeError):
                    receipt_accepts = False
                self.assertEqual(stage_accepts, expected)
                self.assertEqual(receipt_accepts, expected)

    def test_oversize_authorization_fails_before_bridge_or_target(self):
        stage = import_file("stage_authorization_contract", GUARD)
        codec = import_file("stage_receipt_contract", RECEIPT)
        record = copy.deepcopy(self.record)
        record["asset_inventory"] = [
            {"name": "asset%04d-" % i + "a" * 220, "size": 1, "sha256": "f" * 64}
            for i in range(300)
        ]
        encoded = json.dumps(record["asset_inventory"], ensure_ascii=True, sort_keys=True,
                             separators=(",", ":")).encode()
        record["inventory_digest"] = "sha256:" + hashlib.sha256(encoded).hexdigest()
        self.assertLess(len(codec.encode_receipt(receipt_from_authorization(record, codec))), codec.MAX_BYTES)
        with self.assertRaisesRegex(ValueError, "too large"):
            stage.validate(record)

    def test_duplicate_or_excessive_asset_inventory_fails_in_both_contracts(self):
        stage = import_file("stage_authorization_contract", GUARD)
        codec = import_file("stage_receipt_contract", RECEIPT)
        asset = {"name": "asset", "size": 1, "sha256": "f" * 64}
        cases = ([asset, dict(asset)],
                 [{"name": "asset%04d" % i, "size": 1, "sha256": "f" * 64}
                  for i in range(1001)])
        for inventory in cases:
            with self.subTest(count=len(inventory)):
                record = copy.deepcopy(self.record)
                record["asset_inventory"] = inventory
                encoded = json.dumps(inventory, ensure_ascii=True, sort_keys=True,
                                     separators=(",", ":")).encode()
                record["inventory_digest"] = "sha256:" + hashlib.sha256(encoded).hexdigest()
                with self.assertRaises(ValueError):
                    stage.validate(record)
                with self.assertRaises(codec.ReceiptError):
                    codec.encode_receipt(receipt_from_authorization(record, codec))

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
