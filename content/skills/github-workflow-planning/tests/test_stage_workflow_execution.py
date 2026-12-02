"""Exercise the actual stage shell steps with synthetic owner adapters.

These tests check workflow wiring, not GitHub protections or adapter authority.
"""
import hashlib
import base64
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
ENV_SCRIPTS = Path(__file__).resolve().parents[2] / "github-environment-planning" / "assets" / "scripts"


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
        opt_in_dir = self.scripts / "repo-init-env"
        opt_in_dir.mkdir()
        for name in ("repo-opt-in.py", "verify-artifact.py", "verify-stage-artifact.py"):
            shutil.copy(ENV_SCRIPTS / name, opt_in_dir / name)
        # Run the real reader, replacing only its HTTPS transport in these subprocesses.
        # Unknown paths fail instead of falling through to a live network request.
        (self.root / "sitecustomize.py").write_text('''
import io
import json
import os
import urllib.request

class Response(io.BytesIO):
    status = 200

class Opener:
    def open(self, request, timeout):
        if request.get_header("Authorization") != "Bearer reader-token" or timeout != 10:
            raise OSError("unexpected fixture request")
        url = request.full_url
        with open(os.environ["OPT_IN_CALLS"], "a", encoding="utf-8") as calls:
            calls.write(url + "\\n")
        if url == "https://api.github.com/repos/fixture/repo":
            data = {"id": 1, "full_name": "fixture/repo"}
        elif url == "https://api.github.com/repos/fixture/repo/actions/variables/REPO_INIT_STAGE_ENABLED":
            with open(os.environ["ENABLED_FILE"], encoding="utf-8") as enabled:
                value = enabled.read().rstrip("\\n")
            data = {"name": "REPO_INIT_STAGE_ENABLED", "value": value}
        else:
            raise OSError("unexpected fixture URL")
        return Response(json.dumps(data).encode())

urllib.request.build_opener = lambda *handlers: Opener()
''')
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
            "authorized": True, "identity_schema": "repo-init-stage/v2", "repository_id": "1", "pull_request": "10",
            "mode": "candidate", "source_sha": "a" * 40, "artifact_id": "20",
            "base_repository_id": "1", "head_repository_id": "1",
            "base_ref": "refs/heads/main", "head_ref": "refs/heads/release/1.2.3",
            "final_head_sha": "a" * 40, "release_version": "v1.2.3",
            "archive_sha256": hashlib.sha256(self.archive.read_bytes()).hexdigest(),
            "producer_workflow": ".github/workflows/build.yml", "producer_workflow_id": "40",
            "producer_job_id": "42", "producer_check_run_id": "41", "producer_run_id": "30",
            "producer_run_sha": "d" * 40, "producer_workflow_sha": "b" * 40,
            "release_notes_digest": "sha256:" + "e" * 64,
            "producer_attempt": "1", "target": "stage",
            "bundle_path": "build-bundle.tar", "bundle_sha256": hashlib.sha256(b"test bundle").hexdigest(),
            "release_packages": ["example"], "asset_inventory": inventory, "inventory_digest": inventory_digest,
        }
        self.policy = {"version": 1, "repository": "fixture/repo", "repository_id": "1",
                       "producer_workflow": ".github/workflows/build.yml", "producer_workflow_id": "40",
                       "signer_workflow": "fixture/repo/.github/workflows/build.yml", "signer_digest": "b" * 40,
                       "predicate_type": "https://example.org/predicate/v1", "bundle_path": "build-bundle.tar"}
        self.policy_path = self.adapters / "artifact-policy.json"
        self.policy_path.write_text(json.dumps(self.policy))
        predicate = {"repository": "fixture/repo", "repository_id": "1", "producer_workflow_id": "40",
                     "producer_run_id": "30", "producer_attempt": "1", "source_sha": self.record["source_sha"],
                     "artifact_id": "20", "archive_sha256": "sha256:" + self.record["archive_sha256"]}
        certificate = {"runInvocationURI": "https://github.com/fixture/repo/actions/runs/30/attempts/1",
                       "sourceRepositoryIdentifier": "1", "sourceRepositoryURI": "https://github.com/fixture/repo",
                       "sourceRepositoryDigest": "d" * 40}
        statement = {"predicateType": self.policy["predicate_type"], "predicate": predicate,
                     "subject": [{"digest": {"sha256": self.record["bundle_sha256"]}}]}
        payload, signature, cert_bytes = json.dumps(statement).encode(), b"fixture signature", b"fixture certificate"
        b64 = lambda value: base64.b64encode(value).decode("ascii")
        attestation = {"attestation": {"bundle": {
            "mediaType": "application/vnd.dev.sigstore.bundle.v0.3+json",
            "verificationMaterial": {"certificate": {"rawBytes": b64(cert_bytes)}},
            "dsseEnvelope": {"payloadType": "application/vnd.in-toto+json", "payload": b64(payload),
                             "signatures": [{"sig": b64(signature)}]}}},
            "verificationResult": {"signature": {"certificate": certificate}, "statement": statement}}
        self.attestation = self.root / "attestation.json"
        self.attestation.write_text(json.dumps([attestation]))
        identity = hashlib.sha256(b"repo-init-attestation-dsse-cert-v1\0")
        for part in (b"application/vnd.in-toto+json", payload, signature, cert_bytes):
            identity.update(len(part).to_bytes(8, "big"))
            identity.update(part)
        self.record["attestation_digest"] = "sha256:" + identity.hexdigest()
        (self.root / "repo.json").write_text(json.dumps({"id": 1, "full_name": "fixture/repo"}))
        (self.root / "run.json").write_text(json.dumps({"id": 30, "run_attempt": 1, "workflow_id": 40,
            "status": "completed", "conclusion": "success", "event": "push", "head_sha": "d" * 40}))
        (self.root / "artifact.json").write_text(json.dumps({"id": 20, "expired": False,
            "workflow_run": {"id": 30}, "digest": "sha256:" + self.record["archive_sha256"]}))
        self.current = self.root / "current.json"
        self.current.write_text(json.dumps(self.record))
        self.enabled = self.root / "enabled"
        self.enabled.write_text("true\n")
        self.head = self.root / "controller-head"
        self.head.write_text("d" * 40 + "\n")
        self.executable(self.bin / "git", '#!/bin/sh\nif [ "$1" = rev-parse ]; then cat "$HEAD_FILE"; elif [ "$1" = diff ]; then exit 0; else exit 1; fi\n')
        self.executable(self.bin / "gh", '''#!/usr/bin/env python3
import json, os, pathlib, sys
root = pathlib.Path(os.environ["FAKE_GITHUB"])
args = sys.argv[1:]
if os.environ.get("GH_TOKEN") != "job-token":
    sys.exit(97)
if args == ["--version"]:
    print("gh version 2.102.0 (2026-09-30)")
elif args[0] == "attestation":
    if (root / "deny-attestation").exists():
        sys.exit(1)
    expected = {"--signer-workflow": "fixture/repo/.github/workflows/build.yml",
                "--signer-digest": "b" * 40, "--predicate-type": "https://example.org/predicate/v1"}
    if any(option not in args or args[args.index(option) + 1] != value for option, value in expected.items()):
        sys.exit(1)
    with open(os.environ["OPERATIONS"], "a") as log:
        log.write("verify-artifact\\n")
    sys.stdout.buffer.write((root / "attestation.json").read_bytes())
elif args[-1].endswith("/artifacts/20/zip"):
    sys.stdout.buffer.write((root / "fixture.zip").read_bytes())
elif args[-1] == "repos/fixture/repo":
    sys.stdout.buffer.write((root / "repo.json").read_bytes())
elif args[-1].endswith("/runs/30/attempts/1"):
    sys.stdout.buffer.write((root / "run.json").read_bytes())
elif args[-1].endswith("/artifacts/20"):
    sys.stdout.buffer.write((root / "artifact.json").read_bytes())
else:
    sys.exit(1)
''')
        self.executable(self.adapters / "authorize", '#!/bin/sh\ntest "$GH_TOKEN" = job-token || exit 97\necho authorize >> "$OPERATIONS"\ncat "$CURRENT_RECORD"\n')
        for name in ("deploy", "integrate", "verify-serving", "record-evidence"):
            self.executable(self.adapters / name, f'#!/bin/sh\ntest "$GH_TOKEN" = job-token || exit 97\necho {name} >> "$OPERATIONS"\n')
        self.reader_token = "reader-token"
        self.job_token = "job-token"
        self.env = {**os.environ, "PATH": str(self.bin) + os.pathsep + os.environ["PATH"],
                    "PYTHONPATH": str(self.root), "GITHUB_API_URL": "https://api.github.com",
                    "RUNNER_TEMP": str(self.runner), "GITHUB_SHA": "d" * 40,
                    "GITHUB_REPOSITORY": "fixture/repo", "GITHUB_REPOSITORY_ID": "1",
                    "GITHUB_RUN_ID": "30", "GITHUB_RUN_ATTEMPT": "2", "STAGE_CHECK_RUN_ID": "51",
                    "STAGE_RUN_ID": "30", "STAGE_RUN_ATTEMPT": "2",
                    "REQUEST_ID": "request-1", "PREVIOUS": json.dumps(self.record),
                    "FIXTURE_ARCHIVE": str(self.archive), "OPERATIONS": str(self.log),
                    "CURRENT_RECORD": str(self.current), "ENABLED_FILE": str(self.enabled), "FAKE_GITHUB": str(self.root),
                    "GITHUB_OUTPUT": str(self.root / "github-output"),
                    "OPT_IN_CALLS": str(self.root / "opt-in-calls"), "HEAD_FILE": str(self.head)}

    def executable(self, path, content):
        path.write_text(content)
        path.chmod(0o755)

    def run_step(self, name):
        # Execute split workflow steps in the same order and with distinct token scopes.
        groups = {
            "Resolve live stage eligibility": ["Validate controller before preflight", "Read stage opt-in before preflight", name],
            "Recheck eligibility after approval and queueing": ["Validate controller after queueing", "Read stage opt-in after queueing", name],
            "Deploy and verify integration under the stage lock": ["Validate controller before target write", "Read stage opt-in before target write", name,
                "Validate controller before evidence", "Read stage opt-in before evidence", "Recheck authorization and record evidence under the stage lock"],
        }
        for step in groups.get(name, [name]):
            env = dict(self.env)
            env["GH_TOKEN"] = self.reader_token if step.startswith("Read stage opt-in ") else self.job_token
            result = subprocess.run(["bash", "-c", workflow_script(step)], cwd=self.root, env=env,
                                    text=True, capture_output=True)
            if result.returncode:
                return result
        return result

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

    def test_reader_token_is_isolated_from_verification_and_owner_adapters(self):
        workflow = WORKFLOW.read_text()
        blocks = [block for block in workflow.split("      - name: ")[1:]]
        reader_steps = [block for block in blocks if "steps.reader.outputs.token" in block]
        self.assertEqual(len(reader_steps), 4)
        ordered = ["Read stage opt-in before preflight", "Resolve live stage eligibility",
                   "Read stage opt-in after queueing", "Recheck eligibility after approval and queueing",
                   "Download the verified artifact ID and verify its bytes", "Read stage opt-in before target write",
                   "Deploy and verify integration under the stage lock", "Read stage opt-in before evidence",
                   "Recheck authorization and record evidence under the stage lock"]
        offsets = [workflow.index("      - name: " + name + "\n") for name in ordered]
        self.assertEqual(offsets, sorted(offsets))
        for block in reader_steps:
            self.assertTrue(block.startswith("Read stage opt-in "))
            self.assertEqual(block.count("steps.reader.outputs.token"), 1)
            self.assertEqual(block.count("python3 .github/scripts/repo-init-env/repo-opt-in.py --role stage"), 1)
            self.assertNotIn(".github/repo-init-stage/", block)
        for name in ("Resolve live stage eligibility", "Recheck eligibility after approval and queueing",
                     "Download the verified artifact ID and verify its bytes", "Deploy and verify integration under the stage lock",
                     "Recheck authorization and record evidence under the stage lock"):
            block = next(block for block in blocks if block.splitlines()[0] == name)
            self.assertIn("GH_TOKEN: ${{ github.token }}", block)
            self.assertNotIn("steps.reader.outputs.token", block)
        self.prepare()
        result = self.run_step("Deploy and verify integration under the stage lock")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_missing_or_wrong_separate_credentials_fail_closed(self):
        self.reader_token = "wrong-reader"
        result = self.run_step("Recheck eligibility after approval and queueing")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.log.exists())
        self.reader_token = "reader-token"
        self.job_token = "wrong-job-token"
        result = self.run_step("Recheck eligibility after approval and queueing")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.log.exists())

    def test_opt_in_revoked_after_integration_cannot_record_evidence(self):
        self.prepare()
        self.executable(self.adapters / "integrate", '#!/bin/sh\necho integrate >> "$OPERATIONS"\nprintf "false\\n" > "$ENABLED_FILE"\n')
        result = self.run_step("Deploy and verify integration under the stage lock")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.operations(), ["authorize", "verify-artifact", "authorize", "verify-artifact", "deploy", "integrate", "verify-serving"])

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
        self.assertEqual(self.operations(), ["authorize", "verify-artifact", "authorize", "verify-artifact", "deploy", "integrate"])

    def test_preflight_verifies_artifact_before_authorizing_stage(self):
        result = self.run_step("Check stage owner adapters")
        self.assertEqual(result.returncode, 0, result.stderr)
        result = self.run_step("Resolve live stage eligibility")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.operations(), ["authorize", "verify-artifact"])
        self.assertIn("authorized=true", (self.root / "github-output").read_text())

    def test_preflight_missing_policy_or_artifact_verifier_cannot_authorize_stage(self):
        self.policy_path.unlink()
        self.assertNotEqual(self.run_step("Check stage owner adapters").returncode, 0)
        self.assertNotEqual(self.run_step("Resolve live stage eligibility").returncode, 0)
        self.assertFalse((self.root / "github-output").exists())
        self.policy_path.write_text(json.dumps(self.policy))
        (self.scripts / "repo-init-env" / "verify-artifact.py").unlink()
        self.assertNotEqual(self.run_step("Check stage owner adapters").returncode, 0)
        self.assertNotEqual(self.run_step("Resolve live stage eligibility").returncode, 0)
        self.assertFalse((self.root / "github-output").exists())

    def test_failed_attestation_after_queue_blocks_before_artifact_download(self):
        (self.root / "deny-attestation").touch()
        result = self.run_step("Recheck eligibility after approval and queueing")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.operations(), ["authorize"])
        self.assertFalse((self.runner / "stage-artifact.zip").exists())

    def test_candidate_notes_change_while_queued_blocks_before_download(self):
        self.record["release_notes_digest"] = "sha256:" + "f" * 64
        self.current.write_text(json.dumps(self.record))
        result = self.run_step("Recheck eligibility after approval and queueing")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("changed while queued", result.stderr)
        self.assertEqual(self.operations(), ["authorize"])
        self.assertFalse((self.runner / "stage-artifact.zip").exists())

    def test_failed_attestation_before_write_prevents_deploy(self):
        self.prepare()
        (self.root / "deny-attestation").touch()
        result = self.run_step("Deploy and verify integration under the stage lock")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.operations(), ["authorize", "verify-artifact", "authorize"])

    def test_successful_stage_sequence_records_only_after_serving_check(self):
        workflow = WORKFLOW.read_text()
        self.assertIn('STAGE_CHECK_RUN_ID: ${{ job.check_run_id }}', workflow)
        self.assertIn('STAGE_RUN_ID: ${{ github.run_id }}', workflow)
        self.assertIn('STAGE_RUN_ATTEMPT: ${{ github.run_attempt }}', workflow)
        self.prepare()
        self.executable(self.adapters / "record-evidence", '#!/bin/sh\necho record-evidence >> "$OPERATIONS"\nprintf "%s %s %s\\n" "$STAGE_CHECK_RUN_ID" "$STAGE_RUN_ID" "$STAGE_RUN_ATTEMPT" > "$RUNNER_TEMP/identity"\n')
        result = self.run_step("Deploy and verify integration under the stage lock")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.operations(), ["authorize", "verify-artifact", "authorize", "verify-artifact", "deploy", "integrate",
                                             "verify-serving", "authorize", "record-evidence"])
        self.assertEqual(len((self.root / "opt-in-calls").read_text().splitlines()), 6)
        self.assertEqual((self.runner / "identity").read_text(), "51 30 2\n")

    def test_invalid_stage_job_or_attempt_identity_prevents_deployment(self):
        for key, value in (("STAGE_CHECK_RUN_ID", ""), ("STAGE_CHECK_RUN_ID", "0"),
                           ("STAGE_CHECK_RUN_ID", "not-a-number"), ("STAGE_CHECK_RUN_ID", str(1 << 63)),
                           ("STAGE_RUN_ID", "31"),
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
        self.assertEqual(self.operations(), ["authorize", "verify-artifact", "authorize"])

    def test_notes_or_producer_identity_change_before_write_cannot_deploy(self):
        for field, changed in (("release_notes_digest", "sha256:" + "f" * 64),
                               ("producer_job_id", "43"),
                               ("producer_run_sha", "c" * 40),
                               ("producer_workflow_sha", "e" * 40)):
            with self.subTest(field=field):
                self.log.unlink(missing_ok=True)
                self.prepare()
                old = self.record[field]
                self.record[field] = changed
                self.current.write_text(json.dumps(self.record))
                try:
                    result = self.run_step("Deploy and verify integration under the stage lock")
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("changed while queued", result.stderr)
                    self.assertNotIn("deploy", self.operations())
                finally:
                    self.record[field] = old
                    self.current.write_text(json.dumps(self.record))

    def test_unrepresentable_receipt_fields_cannot_reach_target_write(self):
        invalid = (
            ("release_packages", ["@scope/../escape"]),
            ("asset_inventory", [{"name": "../escape", "size": 1, "sha256": "f" * 64}]),
            ("producer_workflow", ".github/workflows/" + "a" * 129 + ".yml"),
            ("target", "stage\nforeign"),
            ("release_version", "v" + "1" * 60 + ".0.0"),
            ("bundle_path", "C:bundle.zip"),
            ("bundle_path", "dir/\x00bundle.zip"),
            ("bundle_path", "a" * 1025),
        )
        for field, changed in invalid:
            with self.subTest(field=field):
                self.log.unlink(missing_ok=True)
                self.prepare()
                old, old_digest = self.record[field], self.record["inventory_digest"]
                self.record[field] = changed
                if field == "asset_inventory":
                    data = json.dumps(changed, ensure_ascii=True, sort_keys=True,
                                      separators=(",", ":")).encode()
                    self.record["inventory_digest"] = "sha256:" + hashlib.sha256(data).hexdigest()
                self.current.write_text(json.dumps(self.record))
                try:
                    result = self.run_step("Deploy and verify integration under the stage lock")
                    self.assertNotEqual(result.returncode, 0)
                    self.assertNotIn("deploy", self.operations())
                finally:
                    self.record[field], self.record["inventory_digest"] = old, old_digest
                    self.current.write_text(json.dumps(self.record))

    def test_scoped_npm_package_survives_preflight_and_queue(self):
        self.record["release_packages"] = ["@scope/pkg"]
        self.current.write_text(json.dumps(self.record))
        self.env["PREVIOUS"] = json.dumps(self.record)
        for step in ("Resolve live stage eligibility", "Recheck eligibility after approval and queueing"):
            result = self.run_step(step)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_oversize_authorization_cannot_reach_target_write(self):
        self.prepare()
        self.record["asset_inventory"] = [
            {"name": "asset%04d-" % i + "a" * 220, "size": 1, "sha256": "f" * 64}
            for i in range(300)
        ]
        data = json.dumps(self.record["asset_inventory"], ensure_ascii=True, sort_keys=True,
                          separators=(",", ":")).encode()
        self.record["inventory_digest"] = "sha256:" + hashlib.sha256(data).hexdigest()
        self.current.write_text(json.dumps(self.record))
        result = self.run_step("Deploy and verify integration under the stage lock")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Stage authorization is too large", result.stderr)
        self.assertNotIn("deploy", self.operations())

    def test_bundle_changed_during_final_authorization_cannot_deploy(self):
        self.prepare()
        self.executable(self.adapters / "authorize", '#!/bin/sh\necho authorize >> "$OPERATIONS"\nprintf substituted > "$RUNNER_TEMP/stage-bundle"\ncat "$CURRENT_RECORD"\n')
        result = self.run_step("Deploy and verify integration under the stage lock")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Bundle bytes changed before deployment", result.stderr)
        self.assertEqual(self.operations(), ["authorize", "verify-artifact", "authorize", "verify-artifact"])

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
        self.assertEqual(self.operations(), ["authorize", "verify-artifact", "authorize"])

    def test_integration_checkout_change_cannot_run_later_adapters(self):
        self.prepare()
        self.executable(self.adapters / "integrate", '#!/bin/sh\necho integrate >> "$OPERATIONS"\nprintf "%040d\\n" 0 > "$HEAD_FILE"\n')
        result = self.run_step("Deploy and verify integration under the stage lock")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.operations(), ["authorize", "verify-artifact", "authorize", "verify-artifact", "deploy", "integrate"])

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
        self.assertEqual(self.operations(), ["authorize", "verify-artifact", "authorize", "verify-artifact", "deploy", "integrate",
                                             "verify-serving", "authorize"])

    def test_record_evidence_checkout_change_fails_job_after_recording(self):
        self.prepare()
        self.executable(self.adapters / "record-evidence", '#!/bin/sh\necho record-evidence >> "$OPERATIONS"\nprintf "%040d\\n" 0 > "$HEAD_FILE"\n')
        result = self.run_step("Deploy and verify integration under the stage lock")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.operations(), ["authorize", "verify-artifact", "authorize", "verify-artifact", "deploy", "integrate",
                                             "verify-serving", "authorize", "record-evidence"])

    def test_changed_artifact_stops_before_deploy(self):
        result = self.run_step("Recheck eligibility after approval and queueing")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.archive.write_bytes(b"substituted artifact")
        result = self.run_step("Download the verified artifact ID and verify its bytes")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("does not match the verified predicate", result.stderr)
        self.assertEqual(self.operations(), ["authorize", "verify-artifact"])

    def test_failed_integration_cannot_record_evidence(self):
        self.prepare()
        self.executable(self.adapters / "integrate", '#!/bin/sh\necho integrate >> "$OPERATIONS"\nexit 1\n')
        result = self.run_step("Deploy and verify integration under the stage lock")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.operations(), ["authorize", "verify-artifact", "authorize", "verify-artifact", "deploy", "integrate"])

    def test_revoked_opt_in_prevents_deployment(self):
        self.prepare()
        self.enabled.write_text("false\n")
        result = self.run_step("Deploy and verify integration under the stage lock")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.operations(), ["authorize", "verify-artifact"])

    def test_failed_serving_check_cannot_record_evidence(self):
        self.prepare()
        self.executable(self.adapters / "verify-serving", '#!/bin/sh\necho verify-serving >> "$OPERATIONS"\nexit 1\n')
        result = self.run_step("Deploy and verify integration under the stage lock")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.operations(), ["authorize", "verify-artifact", "authorize", "verify-artifact", "deploy", "integrate", "verify-serving"])

    def test_archive_changed_during_integration_cannot_record_evidence(self):
        self.prepare()
        self.executable(self.adapters / "integrate", '#!/bin/sh\necho integrate >> "$OPERATIONS"\nprintf extra >> "$RUNNER_TEMP/stage-artifact.zip"\n')
        result = self.run_step("Deploy and verify integration under the stage lock")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("does not match the verified predicate", result.stderr)
        self.assertEqual(self.operations(), ["authorize", "verify-artifact", "authorize", "verify-artifact", "deploy", "integrate", "verify-serving", "authorize"])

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
        self.assertEqual(self.operations(), ["authorize", "verify-artifact", "authorize", "verify-artifact", "deploy", "integrate", "verify-serving", "authorize"])

    def test_notes_change_during_integration_cannot_record_evidence(self):
        self.prepare()
        self.record["release_notes_digest"] = "sha256:" + "f" * 64
        changed = self.root / "changed-notes.json"
        changed.write_text(json.dumps(self.record))
        self.env["CHANGED_RECORD"] = str(changed)
        self.executable(self.adapters / "integrate", '#!/bin/sh\necho integrate >> "$OPERATIONS"\ncp "$CHANGED_RECORD" "$CURRENT_RECORD"\n')
        result = self.run_step("Deploy and verify integration under the stage lock")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("changed while queued", result.stderr)
        self.assertNotIn("record-evidence", self.operations())


if __name__ == "__main__":
    unittest.main()
