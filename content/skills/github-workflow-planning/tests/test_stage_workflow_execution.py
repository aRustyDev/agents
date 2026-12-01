"""Exercise the actual stage shell steps with synthetic owner adapters.

These tests check workflow wiring, not GitHub protections or adapter authority.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import zipfile


ASSETS = Path(__file__).resolve().parents[1] / "assets" / "stage"
WORKFLOW = ASSETS / ".github" / "workflows" / "repo-init-stage.yml"
GUARD = ASSETS / ".github" / "scripts" / "repo-init-stage.py"


def workflow_script(step_name):
    lines = WORKFLOW.read_text().splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == f"- name: {step_name}")
    run = next(i for i in range(start + 1, len(lines)) if lines[i].strip() == "run: |")
    result = []
    for line in lines[run + 1:]:
        if line and not line.startswith("          "):
            break
        result.append(line[10:] if line else "")
    return "\n".join(result) + "\n"


class StageWorkflowExecutionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.runner = self.root / "runner"
        self.runner.mkdir()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.scripts = self.root / ".github" / "scripts"
        self.scripts.mkdir(parents=True)
        shutil.copy(GUARD, self.scripts / "repo-init-stage.py")
        self.adapters = self.root / ".github" / "repo-init-stage"
        self.adapters.mkdir(parents=True)
        self.log = self.root / "operations"
        self.archive = self.root / "fixture.zip"
        with zipfile.ZipFile(self.archive, "w") as archive:
            archive.writestr("build-bundle.tar", b"test bundle")
        inventory = [{"name": "release.tar", "size": 11, "sha256": hashlib.sha256(b"test bundle").hexdigest()}]
        inventory_digest = "sha256:" + hashlib.sha256(json.dumps(
            inventory, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        self.record = {
            "authorized": True, "identity_schema": "repo-init-stage/v1", "repository_id": "1", "pull_request": "10",
            "mode": "candidate", "source_sha": "a" * 40, "artifact_id": "20",
            "base_repository_id": "1", "head_repository_id": "1",
            "base_ref": "refs/heads/main", "head_ref": "refs/heads/release/1.2.3",
            "final_head_sha": "a" * 40, "release_version": "v1.2.3",
            "archive_sha256": hashlib.sha256(self.archive.read_bytes()).hexdigest(),
            "producer_workflow": ".github/workflows/build.yml", "producer_workflow_id": "40",
            "producer_check_run_id": "41", "producer_run_id": "30",
            "producer_attempt": "1", "target": "stage", "attestation_digest": "sha256:" + "b" * 64,
            "bundle_path": "build-bundle.tar", "bundle_sha256": hashlib.sha256(b"test bundle").hexdigest(),
            "release_packages": ["example"], "asset_inventory": inventory, "inventory_digest": inventory_digest,
        }
        self.current = self.root / "current.json"
        self.current.write_text(json.dumps(self.record))
        self.enabled = self.root / "enabled"
        self.enabled.write_text("true\n")
        self.head = self.root / "controller-head"
        self.head.write_text("d" * 40 + "\n")
        self.executable(self.bin / "git", '#!/bin/sh\nif [ "$1" = rev-parse ]; then cat "$HEAD_FILE"; elif [ "$1" = diff ]; then exit 0; else exit 1; fi\n')
        self.executable(self.bin / "gh", '''#!/bin/sh
case "$2" in
  */actions/variables/REPO_INIT_STAGE_ENABLED) cat "$ENABLED_FILE" ;;
  */actions/artifacts/20/zip) cat "$FIXTURE_ARCHIVE" ;;
  *) exit 1 ;;
esac
''')
        self.executable(self.adapters / "authorize", '#!/bin/sh\necho authorize >> "$OPERATIONS"\ncat "$CURRENT_RECORD"\n')
        for name in ("deploy", "integrate", "verify-serving", "record-evidence"):
            self.executable(self.adapters / name, f'#!/bin/sh\necho {name} >> "$OPERATIONS"\n')
        self.env = {**os.environ, "PATH": str(self.bin) + os.pathsep + os.environ["PATH"],
                    "RUNNER_TEMP": str(self.runner), "GITHUB_SHA": "d" * 40,
                    "GITHUB_REPOSITORY": "fixture/repo", "GITHUB_REPOSITORY_ID": "1",
                    "GITHUB_RUN_ID": "30", "GITHUB_RUN_ATTEMPT": "2", "STAGE_CHECK_RUN_ID": "51",
                    "STAGE_RUN_ID": "30", "STAGE_RUN_ATTEMPT": "2",
                    "REQUEST_ID": "request-1", "PREVIOUS": json.dumps(self.record),
                    "FIXTURE_ARCHIVE": str(self.archive), "OPERATIONS": str(self.log),
                    "CURRENT_RECORD": str(self.current), "ENABLED_FILE": str(self.enabled),
                    "HEAD_FILE": str(self.head)}

    def executable(self, path, content):
        path.write_text(content)
        path.chmod(0o755)

    def run_step(self, name):
        return subprocess.run(["bash", "-c", workflow_script(name)], cwd=self.root, env=self.env,
                              text=True, capture_output=True)

    def prepare(self):
        for name in ("Recheck eligibility after approval and queueing",
                     "Download the verified artifact ID and verify its bytes"):
            result = self.run_step(name)
            self.assertEqual(result.returncode, 0, result.stderr)

    def operations(self):
        return self.log.read_text().splitlines()

    def use_real_git(self):
        """Track the synthetic controller so actual index and worktree drift are visible."""
        (self.bin / "git").unlink()
        self.env.update({"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
                         "GIT_AUTHOR_NAME": "Fixture", "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
                         "GIT_COMMITTER_NAME": "Fixture", "GIT_COMMITTER_EMAIL": "fixture@example.invalid"})
        def git(*args):
            return subprocess.run(["git", *args], cwd=self.root, env=self.env, text=True,
                                  capture_output=True, check=True).stdout.strip()
        git("init", "-q")
        git("add", ".github")
        git("-c", "commit.gpgsign=false", "commit", "-qm", "fixture")
        self.env["GITHUB_SHA"] = git("rev-parse", "HEAD")

    def test_staged_controller_drift_in_authorization_stops_before_download(self):
        self.executable(self.adapters / "authorize", '''#!/bin/sh
echo authorize >> "$OPERATIONS"
printf '\\n# drift\\n' >> .github/scripts/repo-init-stage.py
git add .github/scripts/repo-init-stage.py
cat "$CURRENT_RECORD"
''')
        self.use_real_git()
        result = self.run_step("Recheck eligibility after approval and queueing")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.operations(), ["authorize"])

    def test_unstaged_controller_drift_in_integration_stops_before_receipt(self):
        self.executable(self.adapters / "integrate", '''#!/bin/sh
echo integrate >> "$OPERATIONS"
printf '\\n# drift\\n' >> .github/scripts/repo-init-stage.py
''')
        self.use_real_git()
        self.prepare()
        result = self.run_step("Deploy and verify integration under the stage lock")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.operations(), ["authorize", "authorize", "deploy", "integrate"])

    def test_successful_stage_sequence_records_only_after_serving_check(self):
        workflow = WORKFLOW.read_text()
        self.assertIn('STAGE_CHECK_RUN_ID: ${{ job.check_run_id }}', workflow)
        self.assertIn('STAGE_RUN_ID: ${{ github.run_id }}', workflow)
        self.assertIn('STAGE_RUN_ATTEMPT: ${{ github.run_attempt }}', workflow)
        self.prepare()
        self.executable(self.adapters / "record-evidence", '#!/bin/sh\necho record-evidence >> "$OPERATIONS"\nprintf "%s %s %s\\n" "$STAGE_CHECK_RUN_ID" "$STAGE_RUN_ID" "$STAGE_RUN_ATTEMPT" > "$RUNNER_TEMP/identity"\n')
        result = self.run_step("Deploy and verify integration under the stage lock")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.operations(), ["authorize", "authorize", "deploy", "integrate",
                                             "verify-serving", "authorize", "record-evidence"])
        self.assertEqual((self.runner / "identity").read_text(), "51 30 2\n")

    def test_invalid_stage_job_or_attempt_identity_prevents_deployment(self):
        for key, value in (("STAGE_CHECK_RUN_ID", ""), ("STAGE_CHECK_RUN_ID", "0"),
                           ("STAGE_CHECK_RUN_ID", "not-a-number"), ("STAGE_RUN_ID", "31"),
                           ("STAGE_RUN_ATTEMPT", "1"), ("STAGE_RUN_ATTEMPT", "0")):
            with self.subTest(key=key, value=value):
                self.log.unlink(missing_ok=True)
                self.prepare()
                previous = self.env[key]
                self.env[key] = value
                try:
                    result = self.run_step("Deploy and verify integration under the stage lock")
                finally:
                    self.env[key] = previous
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("deploy", self.operations())

    def test_superseded_candidate_before_write_cannot_deploy(self):
        self.prepare()
        self.record["source_sha"] = "e" * 40
        self.record["final_head_sha"] = "e" * 40
        self.current.write_text(json.dumps(self.record))
        result = self.run_step("Deploy and verify integration under the stage lock")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("changed while queued", result.stderr)
        self.assertEqual(self.operations(), ["authorize", "authorize"])

    def test_bundle_changed_during_final_authorization_cannot_deploy(self):
        self.prepare()
        self.executable(self.adapters / "authorize", '#!/bin/sh\necho authorize >> "$OPERATIONS"\nprintf substituted > "$RUNNER_TEMP/stage-bundle"\ncat "$CURRENT_RECORD"\n')
        result = self.run_step("Deploy and verify integration under the stage lock")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Bundle bytes changed before deployment", result.stderr)
        self.assertEqual(self.operations(), ["authorize", "authorize"])

    def test_post_queue_authorization_checkout_change_stops_before_download(self):
        self.executable(self.adapters / "authorize", '#!/bin/sh\necho authorize >> "$OPERATIONS"\nprintf "%040d\\n" 0 > "$HEAD_FILE"\ncat "$CURRENT_RECORD"\n')
        result = self.run_step("Recheck eligibility after approval and queueing")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.operations(), ["authorize"])

    def test_pre_write_authorization_checkout_change_cannot_deploy(self):
        self.prepare()
        self.executable(self.adapters / "authorize", '#!/bin/sh\necho authorize >> "$OPERATIONS"\nprintf "%040d\\n" 0 > "$HEAD_FILE"\ncat "$CURRENT_RECORD"\n')
        result = self.run_step("Deploy and verify integration under the stage lock")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.operations(), ["authorize", "authorize"])

    def test_integration_checkout_change_cannot_run_later_adapters(self):
        self.prepare()
        self.executable(self.adapters / "integrate", '#!/bin/sh\necho integrate >> "$OPERATIONS"\nprintf "%040d\\n" 0 > "$HEAD_FILE"\n')
        result = self.run_step("Deploy and verify integration under the stage lock")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.operations(), ["authorize", "authorize", "deploy", "integrate"])

    def test_final_authorization_checkout_change_cannot_record_evidence(self):
        self.prepare()
        counter = self.root / "authorization-count"
        counter.write_text("0\n")
        self.env["AUTH_COUNT_FILE"] = str(counter)
        self.executable(self.adapters / "authorize", '''#!/bin/sh
echo authorize >> "$OPERATIONS"
count=$(cat "$AUTH_COUNT_FILE")
count=$((count + 1))
printf '%s\\n' "$count" > "$AUTH_COUNT_FILE"
if [ "$count" -eq 2 ]; then printf '%040d\\n' 0 > "$HEAD_FILE"; fi
cat "$CURRENT_RECORD"
''')
        result = self.run_step("Deploy and verify integration under the stage lock")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.operations(), ["authorize", "authorize", "deploy", "integrate",
                                             "verify-serving", "authorize"])

    def test_record_evidence_checkout_change_fails_job_after_recording(self):
        self.prepare()
        self.executable(self.adapters / "record-evidence", '#!/bin/sh\necho record-evidence >> "$OPERATIONS"\nprintf "%040d\\n" 0 > "$HEAD_FILE"\n')
        result = self.run_step("Deploy and verify integration under the stage lock")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.operations(), ["authorize", "authorize", "deploy", "integrate",
                                             "verify-serving", "authorize", "record-evidence"])

    def test_changed_artifact_stops_before_deploy(self):
        result = self.run_step("Recheck eligibility after approval and queueing")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.archive.write_bytes(b"substituted artifact")
        result = self.run_step("Download the verified artifact ID and verify its bytes")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("does not match the verified predicate", result.stderr)
        self.assertEqual(self.operations(), ["authorize"])

    def test_failed_integration_cannot_record_evidence(self):
        self.prepare()
        self.executable(self.adapters / "integrate", '#!/bin/sh\necho integrate >> "$OPERATIONS"\nexit 1\n')
        result = self.run_step("Deploy and verify integration under the stage lock")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.operations(), ["authorize", "authorize", "deploy", "integrate"])

    def test_revoked_opt_in_prevents_deployment(self):
        self.prepare()
        self.enabled.write_text("false\n")
        result = self.run_step("Deploy and verify integration under the stage lock")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.operations(), ["authorize"])

    def test_failed_serving_check_cannot_record_evidence(self):
        self.prepare()
        self.executable(self.adapters / "verify-serving", '#!/bin/sh\necho verify-serving >> "$OPERATIONS"\nexit 1\n')
        result = self.run_step("Deploy and verify integration under the stage lock")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.operations(), ["authorize", "authorize", "deploy", "integrate", "verify-serving"])

    def test_archive_changed_during_integration_cannot_record_evidence(self):
        self.prepare()
        self.executable(self.adapters / "integrate", '#!/bin/sh\necho integrate >> "$OPERATIONS"\nprintf extra >> "$RUNNER_TEMP/stage-artifact.zip"\n')
        result = self.run_step("Deploy and verify integration under the stage lock")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("does not match the verified predicate", result.stderr)
        self.assertEqual(self.operations(), ["authorize", "authorize", "deploy", "integrate", "verify-serving", "authorize"])

    def test_superseded_candidate_after_integration_cannot_record_evidence(self):
        self.prepare()
        self.record["source_sha"] = "e" * 40
        self.record["final_head_sha"] = "e" * 40
        changed = self.root / "changed.json"
        changed.write_text(json.dumps(self.record))
        self.env["CHANGED_RECORD"] = str(changed)
        self.executable(self.adapters / "integrate", '#!/bin/sh\necho integrate >> "$OPERATIONS"\ncp "$CHANGED_RECORD" "$CURRENT_RECORD"\n')
        result = self.run_step("Deploy and verify integration under the stage lock")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("changed while queued", result.stderr)
        self.assertEqual(self.operations(), ["authorize", "authorize", "deploy", "integrate", "verify-serving", "authorize"])


if __name__ == "__main__":
    unittest.main()
