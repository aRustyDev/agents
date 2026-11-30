"""Exercise controller-checkout guards in the real deployment workflow steps."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


WORKFLOWS = Path(__file__).resolve().parents[1] / "assets" / "wrappers" / ".github" / "workflows"
GUARD = WORKFLOWS.parent / "scripts" / "repo-init-deploy.py"


def script_for(workflow, name):
    lines = workflow.read_text().splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == f"- name: {name}")
    run = next(i for i in range(start + 1, len(lines)) if lines[i].strip() == "run: |")
    script = []
    for line in lines[run + 1:]:
        if line and not line.startswith("          "):
            break
        script.append(line[10:] if line else "")
    return "\n".join(script) + "\n"


class DeploymentControllerTests(unittest.TestCase):
    def prepare_handoff(self, root, role, env):
        scripts = root / ".github" / "scripts"
        scripts.mkdir(parents=True, exist_ok=True)
        shutil.copy(GUARD, scripts / "repo-init-deploy.py")
        bundle = root / "repo-init-deploy-bundle"
        bundle.write_bytes(b"expected artifact")
        env.update(GITHUB_REPOSITORY_ID="1", PRODUCER_RUN="2", PRODUCER_ATTEMPT="3",
                   SOURCE_SHA="a" * 40, TARGET="target", ARTIFACT_ID="4",
                   RELEASE_ID="5", STABLE_TAG="v1.2.3")
        record = {"authorized": True, "repository_id": "1", "producer_run_id": "2",
                  "producer_attempt": "3", "source_sha": "a" * 40, "target": "target",
                  "role": role, "bundle_sha256": hashlib.sha256(bundle.read_bytes()).hexdigest()}
        if role == "prod":
            record.update(release_id="5", stable_tag="v1.2.3", published_immutable=True,
                          inventory_digest="sha256:" + "b" * 64)
        else:
            record["artifact_id"] = "4"
        (root / "repo-init-deploy-authorization.json").write_text(json.dumps(record))
        return bundle

    def test_wrong_controller_checkout_stops_before_owner_or_api_calls(self):
        steps = ("Verify activation, target, policy and artifact",
                 "Recheck eligibility after approval and queue", "Deploy verified artifact")
        for role in ("preview", "dev", "prod"):
            workflow = WORKFLOWS / f"deploy-{role}.yml"
            self.assertEqual(workflow.read_text().count("ref: ${{ github.sha }}"), 2)
            for step in steps:
                with self.subTest(role=role, step=step), tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    bindir = root / "bin"
                    bindir.mkdir()
                    marker = root / "calls"
                    git = bindir / "git"
                    git.write_text('#!/bin/sh\nprintf "%s\\n" "$OBSERVED_SHA"\n')
                    git.chmod(0o755)
                    gh = bindir / "gh"
                    gh.write_text('#!/bin/sh\necho github >> "$CALLS"\n')
                    gh.chmod(0o755)
                    owner = root / ".github" / "scripts" / "repo-init"
                    owner.mkdir(parents=True)
                    for name in (f"verify-{role}.sh", f"deploy-{role}.sh"):
                        (owner / name).write_text('echo owner >> "$CALLS"\n')
                    env = {**os.environ, "PATH": str(bindir) + os.pathsep + os.environ["PATH"],
                           "GITHUB_SHA": "a" * 40, "OBSERVED_SHA": "b" * 40,
                           "CALLS": str(marker), "RUNNER_TEMP": str(root)}
                    result = subprocess.run(["bash", "-c", script_for(workflow, step)], cwd=root,
                                            env=env, text=True, capture_output=True)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(marker.exists(), result.stderr)
                    if step == "Deploy verified artifact":
                        env["OBSERVED_SHA"] = env["GITHUB_SHA"]
                        self.prepare_handoff(root, role, env)
                        result = subprocess.run(["bash", "-c", script_for(workflow, step)], cwd=root,
                                                env=env, text=True, capture_output=True)
                        self.assertEqual(result.returncode, 0, result.stderr)
                        self.assertEqual(marker.read_text().splitlines(), ["owner"])

    def test_changed_bundle_after_recheck_never_reaches_deploy(self):
        for role in ("preview", "dev", "prod"):
            with self.subTest(role=role), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                bindir = root / "bin"
                bindir.mkdir()
                git = bindir / "git"
                git.write_text('#!/bin/sh\nprintf "%s\\n" "$GITHUB_SHA"\n')
                git.chmod(0o755)
                owner = root / ".github" / "scripts" / "repo-init"
                owner.mkdir(parents=True)
                marker = root / "deployed"
                (owner / f"deploy-{role}.sh").write_text('echo deployed > "$MARKER"\n')
                env = {**os.environ, "PATH": str(bindir) + os.pathsep + os.environ["PATH"],
                       "GITHUB_SHA": "a" * 40, "RUNNER_TEMP": str(root), "MARKER": str(marker)}
                bundle = self.prepare_handoff(root, role, env)
                guard = root / ".github" / "scripts" / "repo-init-deploy.py"
                args = ["python3", str(guard), "--role", role, "--authorization",
                        str(root / "repo-init-deploy-authorization.json"), "--bundle", str(bundle)]
                initial = subprocess.run(args, env=env, text=True, capture_output=True)
                self.assertEqual(initial.returncode, 0, initial.stderr)
                bundle.write_bytes(b"substituted artifact")
                result = subprocess.run(["bash", "-c", script_for(WORKFLOWS / f"deploy-{role}.yml",
                                         "Deploy verified artifact")], cwd=root, env=env,
                                        text=True, capture_output=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Deployment bundle differs from verified bytes", result.stderr)
                self.assertFalse(marker.exists())


if __name__ == "__main__":
    unittest.main()
