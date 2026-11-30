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
OPT_IN = Path(__file__).resolve().parents[2] / "github-environment-planning" / "assets" / "scripts" / "repo-opt-in.py"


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
        shutil.copy(OPT_IN, opt_in_dir / "repo-opt-in.py")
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
        if request.get_header("Authorization") != "Bearer fixture-token" or timeout != 10:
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
        self.record = {
            "authorized": True, "repository_id": "1", "pull_request": "10",
            "mode": "candidate", "source_sha": "a" * 40, "artifact_id": "20",
            "archive_sha256": hashlib.sha256(self.archive.read_bytes()).hexdigest(),
            "producer_workflow": ".github/workflows/build.yml", "producer_run_id": "30",
            "producer_attempt": "1", "target": "stage", "attestation_digest": "sha256:" + "b" * 64,
            "bundle_path": "build-bundle.tar", "bundle_sha256": hashlib.sha256(b"test bundle").hexdigest(),
            "inventory_digest": "sha256:" + "c" * 64,
        }
        self.current = self.root / "current.json"
        self.current.write_text(json.dumps(self.record))
        self.enabled = self.root / "enabled"
        self.enabled.write_text("true\n")
        self.executable(self.bin / "git", '#!/bin/sh\nprintf "%s\\n" "$GITHUB_SHA"\n')
        self.executable(self.bin / "gh", '''#!/bin/sh
case "$2" in
  */actions/artifacts/20/zip) cat "$FIXTURE_ARCHIVE" ;;
  *) exit 1 ;;
esac
''')
        self.executable(self.adapters / "authorize", '#!/bin/sh\necho authorize >> "$OPERATIONS"\ncat "$CURRENT_RECORD"\n')
        for name in ("deploy", "integrate", "verify-serving", "record-evidence"):
            self.executable(self.adapters / name, f'#!/bin/sh\necho {name} >> "$OPERATIONS"\n')
        self.env = {**os.environ, "PATH": str(self.bin) + os.pathsep + os.environ["PATH"],
                    "PYTHONPATH": str(self.root), "GH_TOKEN": "fixture-token", "GITHUB_API_URL": "https://api.github.com",
                    "RUNNER_TEMP": str(self.runner), "GITHUB_SHA": "d" * 40,
                    "GITHUB_REPOSITORY": "fixture/repo", "GITHUB_REPOSITORY_ID": "1",
                    "REQUEST_ID": "request-1", "PREVIOUS": json.dumps(self.record),
                    "FIXTURE_ARCHIVE": str(self.archive), "OPERATIONS": str(self.log),
                    "CURRENT_RECORD": str(self.current), "ENABLED_FILE": str(self.enabled),
                    "OPT_IN_CALLS": str(self.root / "opt-in-calls")}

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

    def test_successful_stage_sequence_records_only_after_serving_check(self):
        self.prepare()
        result = self.run_step("Deploy and verify integration under the stage lock")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.operations(), ["authorize", "authorize", "deploy", "integrate",
                                             "verify-serving", "authorize", "record-evidence"])
        self.assertEqual(len((self.root / "opt-in-calls").read_text().splitlines()), 6)

    def test_superseded_candidate_before_write_cannot_deploy(self):
        self.prepare()
        self.record["source_sha"] = "e" * 40
        self.current.write_text(json.dumps(self.record))
        result = self.run_step("Deploy and verify integration under the stage lock")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("changed while queued", result.stderr)
        self.assertEqual(self.operations(), ["authorize", "authorize"])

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

    def test_superseded_candidate_after_integration_cannot_record_evidence(self):
        self.prepare()
        self.record["source_sha"] = "e" * 40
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
