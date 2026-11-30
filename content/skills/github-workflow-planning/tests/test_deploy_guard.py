import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


GUARD = Path(__file__).resolve().parents[1] / "assets" / "wrappers" / ".github" / "scripts" / "repo-init-deploy.py"


class DeployGuardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.bundle = self.root / "bundle"
        self.bundle.write_bytes(b"verified payload")
        self.authorization = self.root / "auth.json"
        self.env = {**os.environ, "GITHUB_REPOSITORY_ID": "1", "PRODUCER_RUN": "2", "PRODUCER_ATTEMPT": "3", "SOURCE_SHA": "a" * 40, "TARGET": "dev-1", "ARTIFACT_ID": "4", "RELEASE_ID": "5", "STABLE_TAG": "v1.2.3"}
        self.record = {"authorized": True, "role": "dev", "repository_id": "1", "producer_run_id": "2", "producer_attempt": "3", "source_sha": "a" * 40, "target": "dev-1", "artifact_id": "4", "bundle_sha256": hashlib.sha256(self.bundle.read_bytes()).hexdigest()}

    def check(self, role="dev"):
        self.authorization.write_text(json.dumps(self.record))
        return subprocess.run([sys.executable, str(GUARD), "--role", role, "--authorization", str(self.authorization), "--bundle", str(self.bundle)], env=self.env, text=True, capture_output=True)

    def test_correct_bundle_passes_and_changed_bytes_fail(self):
        self.assertEqual(self.check().returncode, 0)
        self.bundle.write_bytes(b"different payload")
        self.assertNotEqual(self.check().returncode, 0)

    def test_rejects_wrong_repository_source_attempt_or_artifact(self):
        for field in ("repository_id", "source_sha", "producer_attempt", "artifact_id", "target"):
            old = self.record[field]
            self.record[field] = "different"
            with self.subTest(field=field):
                self.assertNotEqual(self.check().returncode, 0)
            self.record[field] = old

    def test_production_requires_exact_immutable_release_and_inventory(self):
        self.record.update(role="prod", release_id="5", stable_tag="v1.2.3", published_immutable=True, inventory_digest="sha256:" + "b" * 64)
        self.assertEqual(self.check("prod").returncode, 0)
        for field, invalid in (("published_immutable", False), ("release_id", "6"), ("stable_tag", "v1.2.4"), ("inventory_digest", "missing")):
            old = self.record[field]
            self.record[field] = invalid
            with self.subTest(field=field):
                self.assertNotEqual(self.check("prod").returncode, 0)
            self.record[field] = old

    def test_denied_and_missing_bundle_fail_closed(self):
        self.record["authorized"] = False
        self.assertNotEqual(self.check().returncode, 0)
        self.record["authorized"] = True
        self.bundle.unlink()
        self.assertNotEqual(self.check().returncode, 0)

    def test_duplicate_identity_keys_are_rejected(self):
        # The guard and deploy adapter must not disagree about which value wins.
        valid = json.dumps(self.record)
        for duplicate in ('"target":"other",', '"authorized":false,'):
            with self.subTest(duplicate=duplicate):
                self.authorization.write_text("{" + duplicate + valid[1:])
                result = subprocess.run([sys.executable, str(GUARD), "--role", "dev", "--authorization",
                                         str(self.authorization), "--bundle", str(self.bundle)],
                                        env=self.env, text=True, capture_output=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Duplicate deployment authorization field", result.stderr)


if __name__ == "__main__":
    unittest.main()
