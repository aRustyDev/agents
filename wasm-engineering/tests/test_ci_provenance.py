"""Exercise the release boundary offline. Signature-verifier stubs here cover wiring only."""
from copy import deepcopy
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import ci_provenance as ci
import signed_worker as worker

RECEIPT = json.loads((ROOT / "reports/worker-p0/signed-staging-version.json").read_text())
POLICY = {"repository": "example/fixture", "ref": "refs/heads/build", "revision": "a" * 40}


class CiProvenanceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        historical = int(datetime.fromisoformat(RECEIPT["verified_at"]).timestamp())
        verify_package = worker.verified_package
        verification_time = patch.object(worker, "verified_package",
                                         side_effect=lambda p, t: verify_package(p, t, at=historical))
        verification_time.start()
        self.addCleanup(verification_time.stop)
        self.policy = self.root / "policy.json"
        self.policy.write_text(json.dumps(POLICY))
        self.archive = self.root / ci.ARCHIVE
        self.archive.write_bytes(b"test-only upstream archive")
        self.inputs = ci.Evidence(self.policy, self.root, self.archive)
        stub = patch.object(ci, "UPSTREAM_SHA", sha256(self.archive.read_bytes()).hexdigest())
        stub.start()
        self.addCleanup(stub.stop)
        self.hashes = RECEIPT["readback"]["modules"]
        self.record = {"format": "wasm-engineering/ci-build/v1", "revision": POLICY["revision"],
                       "materials": ci.expected_materials(), "modules": {k: v["sha256"] for k, v in self.hashes.items()}}
        self.record_path = self.root / "build-record.json"
        self.record_path.write_text(json.dumps(self.record))

    def attempt(self, inputs):
        transport = Mock(side_effect=AssertionError("provider contacted"))
        try:
            worker.stage(worker.PACKAGE, RECEIPT["target"], self.root / "journal", ci=inputs, connect=transport)
        finally:
            transport.assert_not_called()
            self.assertFalse((self.root / "journal").exists())

    def test_missing_provenance_and_substituted_or_missing_archive(self):
        with self.assertRaisesRegex(RuntimeError, "supply independent"):
            self.attempt(None)
        self.archive.write_bytes(b"substitute")
        with self.assertRaisesRegex(RuntimeError, "substituted"):
            self.attempt(self.inputs)
        self.archive.unlink()
        with self.assertRaises(FileNotFoundError):
            self.attempt(self.inputs)

    def test_attested_inventory_must_match_in_full(self):
        with patch.object(ci, "verify_builder", return_value={"stub": True}), patch.object(
                ci, "verify_upstream", return_value={"stub": True}):
            self.assertEqual(ci.verify(self.inputs, self.hashes)["record_sha256"], sha256(self.record_path.read_bytes()).hexdigest())
            for field, key in [("materials", ci.UPSTREAM_URI), ("materials", "Cargo.lock"),
                               ("modules", "index.js"), ("modules", "arithmetic.js"), ("modules", "arithmetic_bg.wasm")]:
                for change in ("missing", "different"):
                    doc = deepcopy(self.record)
                    if change == "missing":
                        del doc[field][key]
                    else:
                        doc[field][key] = "f" * 64
                    with self.subTest(field=field, key=key, change=change):
                        self.record_path.write_text(json.dumps(doc))
                        with self.assertRaisesRegex(RuntimeError, "CI record differs"):
                            self.attempt(self.inputs)
            doc = {**self.record, "revision": "b" * 40}
            self.record_path.write_text(json.dumps(doc))
            with self.assertRaisesRegex(RuntimeError, "CI record differs"):
                self.attempt(self.inputs)

    def test_verified_ci_is_recorded_and_same_bytes_are_sent(self):
        tag, body, expected = worker.payload(RECEIPT["target"], worker.PACKAGE)
        version_id = RECEIPT["version_id"]
        version = {**body, "id": version_id, "number": 1, "created_on": worker.now()}
        calls = []
        def call(method, path, data=None):
            calls.append(method)
            if path.endswith("/deployments"):
                return {"deployments": [{"created_on": "test", "id": "prior", "versions": []}]}
            if method == "POST":
                self.assertEqual(data, body)
                return {"id": version_id}
            return version
        with patch.object(ci, "verify", return_value={"record_sha256": "test-only"}) as verifier:
            journal = worker.stage(worker.PACKAGE, RECEIPT["target"], self.root / "journal", ci=self.inputs,
                                   connect=lambda: call)
        verifier.assert_called_once_with(self.inputs, expected)
        self.assertEqual(journal["manifest_tag"], tag)
        self.assertEqual(journal["ci_provenance"], {"record_sha256": "test-only"})
        self.assertEqual(calls, ["GET", "POST", "GET", "GET"])
