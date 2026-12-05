"""Offline regression checks for the signed Worker upload boundary and its preserved receipt."""
import base64
from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "examples/worker-security"))
import signed_worker as gate
from check_signed import controls

RECEIPT = ROOT / "reports/worker-p0/signed-staging-version.json"
OBS = json.loads(RECEIPT.read_text())
TARGET = OBS["target"]
AT = int(datetime.fromisoformat(OBS["verified_at"]).timestamp())


class SignedWorkerTests(unittest.TestCase):
    def test_recorded_signature_and_controls(self):
        result = controls(TARGET, historical_time=AT)
        recorded = json.loads((RECEIPT.parent / "signed-package-controls.json").read_text())
        for field in ("controls", "issuer", "producer", "alternate", "modules", "manifest_sha256"):
            self.assertEqual(result[field], recorded[field])
        self.assertEqual(recorded["local_worker"]["response"], {"status": 200, "body": "42"})
        self.assertEqual(recorded["transport_connections"], 0)
        self.assertTrue(recorded["alternate_signature_valid_under_same_issuer"])
        self.assertEqual(gate.replay(gate.PACKAGE, TARGET, RECEIPT), OBS["version_id"])

    def test_scope_and_unlisted_module_stop_before_connect(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            copy = root / "package"
            shutil.copytree(gate.PACKAGE, copy)
            original = gate.verified_package
            with patch.object(gate, "verified_package", side_effect=lambda p,t: original(p,t,at=AT)):
                with self.assertRaisesRegex(RuntimeError, "signed target"):
                    gate.stage(copy, dict(TARGET, worker="different-staging"), root/"out", connect=self.fail)
                (copy / "modules" / "additional.js").write_bytes(b"")
                with self.assertRaisesRegex(RuntimeError, "expected exactly"):
                    gate.stage(copy, TARGET, root/"out", connect=self.fail)
            self.assertFalse((root/"out").exists())

    def test_verified_snapshot_survives_source_change_and_readback_checks_actual_bytes(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            copy = root / "package"
            shutil.copytree(gate.PACKAGE, copy)
            original = gate.verified_package
            with patch.object(gate, "verified_package", side_effect=lambda p,t: original(p,t,at=AT)):
                tag, body, expected = gate.payload(TARGET, copy)
            (copy/"modules"/"index.js").write_bytes(b"changed after verification")
            version = {**deepcopy(body), "id": OBS["version_id"], "number": 1, "created_on": "fixture"}
            call = lambda method, path: version
            self.assertEqual(gate.read_version(call, "/versions", version["id"], tag, expected)["modules"], expected)
            version["modules"][0]["content_base64"] = base64.b64encode(b"changed on server").decode()
            with self.assertRaisesRegex(RuntimeError, "remote module bytes differ"):
                gate.read_version(call, "/versions", version["id"], tag, expected)
            version["annotations"]["workers/tag"] = "different"
            with self.assertRaisesRegex(RuntimeError, "annotation differs"):
                gate.read_version(call, "/versions", version["id"], tag, expected)
