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
        steps = ("Check repository opt-in", "Verify activation, target, policy and artifact",
                 "Recheck repository opt-in after approval and queue",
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


    def test_verifier_checkout_change_stops_before_ready_or_handoff_guard(self):
        for role in ("preview", "dev", "prod"):
            for step in ("Verify activation, target, policy and artifact",
                         "Recheck eligibility after approval and queue"):
                for drift, enabled in ((False, True), (True, True), (False, False)):
                    with self.subTest(role=role, step=step, drift=drift, enabled=enabled), tempfile.TemporaryDirectory() as directory:
                        root = Path(directory)
                        bindir = root / "bin"
                        bindir.mkdir()
                        (bindir / "git").write_text('#!/bin/sh\ncat "$HEAD_FILE"\n')
                        (bindir / "git").chmod(0o755)
                        scripts = root / ".github" / "scripts"
                        owner = scripts / "repo-init"
                        owner.mkdir(parents=True)
                        opt_in = scripts / "repo-init-env"
                        opt_in.mkdir()
                        (opt_in / "repo-opt-in.py").write_text(
                            'import os, sys\nfrom pathlib import Path\n'
                            'assert sys.argv[1:] == ["--role", os.environ["EXPECTED_ROLE"]]\n'
                            'assert os.environ["GH_TOKEN"] == "reader-token"\n'
                            'Path(os.environ["OPT_IN_CALLS"]).write_text(sys.argv[2])\n'
                            'sys.exit(0 if os.environ["OPT_IN_ENABLED"] == "true" else 1)\n')
                        (owner / f"verify-{role}.sh").write_text(
                            'set -e\ntest "$GH_TOKEN" = job-token\necho verified >> "$CALLS"\nprintf "%s\\n" "$NEXT_SHA" > "$HEAD_FILE"\n')
                        (scripts / "repo-init-deploy.py").write_text(
                            'import os\nfrom pathlib import Path\n'
                            'Path(os.environ["CALLS"]).open("a").write("guard\\n")\n')
                        head = root / "head"
                        head.write_text("a" * 40 + "\n")
                        calls = root / "calls"
                        opt_in_calls = root / "opt-in-calls"
                        output = root / "github-output"
                        env = {**os.environ, "PATH": str(bindir) + os.pathsep + os.environ["PATH"],
                               "GITHUB_SHA": "a" * 40, "GITHUB_REPOSITORY": "fixture/repo",
                               "HEAD_FILE": str(head), "NEXT_SHA": ("b" if drift else "a") * 40,
                               "CALLS": str(calls), "RUNNER_TEMP": str(root), "GITHUB_OUTPUT": str(output),
                               "EXPECTED_ROLE": role, "OPT_IN_CALLS": str(opt_in_calls),
                               "OPT_IN_ENABLED": "true" if enabled else "false"}
                        workflow = WORKFLOWS / f"deploy-{role}.yml"
                        reader_step = ("Check repository opt-in" if step.startswith("Verify") else
                                       "Recheck repository opt-in after approval and queue")
                        reader = subprocess.run(["bash", "-c", script_for(workflow, reader_step)],
                                                cwd=root, env={**env, "GH_TOKEN": "reader-token"},
                                                text=True, capture_output=True)
                        self.assertEqual(reader.returncode == 0, enabled, reader.stderr)
                        # GitHub only executes the next step when the preceding step succeeds.
                        result = (subprocess.run(["bash", "-c", script_for(workflow, step)],
                                                 cwd=root, env={**env, "GH_TOKEN": "job-token"},
                                                 text=True, capture_output=True) if enabled else reader)
                        self.assertEqual(result.returncode == 0, enabled and not drift, result.stderr)
                        self.assertEqual(opt_in_calls.read_text(), role)
                        if enabled:
                            self.assertEqual(calls.read_text().splitlines(),
                                             ["verified"] if drift or step.startswith("Verify") else ["verified", "guard"])
                        else:
                            self.assertFalse(calls.exists())
                        if step.startswith("Verify"):
                            self.assertEqual(output.exists(), enabled and not drift)
                            if enabled and not drift:
                                self.assertIn("ready=true", output.read_text())

    def test_opt_in_token_is_exclusive_to_reader_steps(self):
        for role in ("preview", "dev", "prod"):
            with self.subTest(role=role):
                workflow = (WORKFLOWS / f"deploy-{role}.yml").read_text()
                steps = workflow.split("      - name: ")
                for name in ("Check repository opt-in",
                             "Recheck repository opt-in after approval and queue"):
                    section = next(part for part in steps if part.startswith(name + "\n"))
                    self.assertIn("GH_TOKEN: ${{ steps.reader.outputs.token }}", section)
                    self.assertIn(f"repo-opt-in.py --role {role}", section)
                    self.assertNotIn(".github/scripts/repo-init/verify-", section)
                for name in ("Verify activation, target, policy and artifact",
                             "Recheck eligibility after approval and queue"):
                    section = next(part for part in steps if part.startswith(name + "\n"))
                    self.assertIn("GH_TOKEN: ${{ github.token }}", section)
                    self.assertNotIn("steps.reader.outputs.token", section)
                    self.assertNotIn("repo-opt-in.py", section)
                self.assertEqual(workflow.count("GH_TOKEN: ${{ steps.reader.outputs.token }}"), 2)

    def test_deployer_checkout_change_fails_job_after_target_write(self):
        for role in ("preview", "dev", "prod"):
            for drift in (False, True):
                with self.subTest(role=role, drift=drift), tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    bindir = root / "bin"
                    bindir.mkdir()
                    (bindir / "git").write_text('#!/bin/sh\ncat "$HEAD_FILE"\n')
                    (bindir / "git").chmod(0o755)
                    owner = root / ".github" / "scripts" / "repo-init"
                    owner.mkdir(parents=True)
                    (owner / f"deploy-{role}.sh").write_text(
                        'echo deployed > "$MARKER"\nprintf "%s\\n" "$NEXT_SHA" > "$HEAD_FILE"\n')
                    head = root / "head"
                    head.write_text("a" * 40 + "\n")
                    marker = root / "deployed"
                    env = {**os.environ, "PATH": str(bindir) + os.pathsep + os.environ["PATH"],
                           "GITHUB_SHA": "a" * 40, "HEAD_FILE": str(head),
                           "NEXT_SHA": ("b" if drift else "a") * 40, "RUNNER_TEMP": str(root),
                           "MARKER": str(marker)}
                    self.prepare_handoff(root, role, env)
                    result = subprocess.run(["bash", "-c", script_for(WORKFLOWS / f"deploy-{role}.yml",
                                             "Deploy verified artifact")], cwd=root, env=env,
                                            text=True, capture_output=True)
                    self.assertEqual(result.returncode == 0, not drift, result.stderr)
                    self.assertTrue(marker.exists())


class TrackedControllerDriftTests(unittest.TestCase):
    """Run actual workflow steps against a real checkout, index and worktree."""

    def exercise(self, role, step, *, before=None, during=None):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            repo = root / "repo"
            repo.mkdir()
            bindir = root / "bin"
            bindir.mkdir()
            owner = repo / ".github" / "scripts" / "repo-init"
            owner.mkdir(parents=True)
            optin = owner.parent / "repo-init-env" / "repo-opt-in.py"
            optin.parent.mkdir()
            tracked = repo / "controller.txt"
            tracked.write_text("reviewed controller\n")
            gh = bindir / "gh"
            gh.write_text('#!/bin/sh\necho github >> "$CALLS"\nprintf "true\\n"\n')
            gh.chmod(0o755)
            mutation = ''
            if during:
                mutation = 'printf "changed\\n" > controller.txt\n'
                if during == "staged":
                    mutation += 'git add -- controller.txt\n'
            optin_step = step in ("Check repository opt-in", "Recheck repository opt-in after approval and queue")
            optin_mutation = ''
            if during and optin_step:
                optin_mutation = 'Path("controller.txt").write_text("changed\\n")\n'
                if during == "staged":
                    optin_mutation += 'subprocess.run(["git", "add", "--", "controller.txt"], check=True)\n'
            optin.write_text('import os, subprocess\nfrom pathlib import Path\n'
                             'Path(os.environ["CALLS"]).open("a").write("opt-in\\n")\n' + optin_mutation)
            for action in ("verify", "deploy"):
                script = owner / f"{action}-{role}.sh"
                relevant = not optin_step and (action == "verify") == (step != "Deploy verified artifact")
                script.write_text(f'echo {action} >> "$CALLS"\n' + (mutation if relevant else ''))
            (owner.parent / "repo-init-deploy.py").write_text(
                'import os\nfrom pathlib import Path\n'
                'Path(os.environ["CALLS"]).open("a").write("guard\\n")\n')
            subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
            subprocess.run(["git", "add", "."], cwd=repo, check=True)
            subprocess.run(["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                            "-c", "commit.gpgsign=false", "commit", "-qm", "fixture"], cwd=repo, check=True)
            sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()
            if before:
                tracked.write_text("changed\n")
                if before == "staged":
                    subprocess.run(["git", "add", "--", "controller.txt"], cwd=repo, check=True)
            calls = root / "calls"
            output = root / "github-output"
            env = {**os.environ, "PATH": str(bindir) + os.pathsep + os.environ["PATH"],
                   "GITHUB_SHA": sha, "GITHUB_REPOSITORY": "fixture/repo", "CALLS": str(calls),
                   "RUNNER_TEMP": str(root), "GITHUB_OUTPUT": str(output)}
            result = subprocess.run(["bash", "-c", script_for(WORKFLOWS / f"deploy-{role}.yml", step)],
                                    cwd=repo, env=env, text=True, capture_output=True)
            return result, calls.read_text().splitlines() if calls.exists() else [], output.read_text() if output.exists() else ""

    def test_existing_tracked_and_index_drift_blocks_each_step_before_calls(self):
        steps = ("Check repository opt-in", "Recheck repository opt-in after approval and queue",
                 "Verify activation, target, policy and artifact",
                 "Recheck eligibility after approval and queue", "Deploy verified artifact")
        for role in ("preview", "dev", "prod"):
            for step in steps:
                for drift in ("unstaged", "staged"):
                    with self.subTest(role=role, step=step, drift=drift):
                        result, calls, output = self.exercise(role, step, before=drift)
                        self.assertNotEqual(result.returncode, 0)
                        self.assertEqual(calls, [])
                        self.assertEqual(output, "")

    def test_owner_drift_fails_before_success_or_following_guard(self):
        steps = ("Check repository opt-in", "Recheck repository opt-in after approval and queue",
                 "Verify activation, target, policy and artifact",
                 "Recheck eligibility after approval and queue", "Deploy verified artifact")
        for role in ("preview", "dev", "prod"):
            for step in steps:
                for drift in (None, "unstaged", "staged"):
                    with self.subTest(role=role, step=step, drift=drift):
                        result, calls, output = self.exercise(role, step, during=drift)
                        self.assertEqual(result.returncode == 0, drift is None, result.stderr)
                        if "opt-in" in step:
                            self.assertEqual(calls, ["opt-in"])
                        elif step.startswith("Verify"):
                            self.assertEqual(calls, ["verify"])
                            self.assertEqual("ready=true" in output, drift is None)
                        elif step.startswith("Recheck"):
                            self.assertEqual(calls, ["verify"] + (["guard"] if drift is None else []))
                        else:
                            # The deployer has already run; its write cannot be undone.
                            self.assertEqual(calls, ["guard", "deploy"])


if __name__ == "__main__":
    unittest.main()
