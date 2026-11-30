"""Exercise controller-checkout guards in the real deployment workflow steps."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


WORKFLOWS = Path(__file__).resolve().parents[1] / "assets" / "wrappers" / ".github" / "workflows"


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
                        result = subprocess.run(["bash", "-c", script_for(workflow, step)], cwd=root,
                                                env=env, text=True, capture_output=True)
                        self.assertEqual(result.returncode, 0, result.stderr)
                        self.assertEqual(marker.read_text().splitlines(), ["owner"])


if __name__ == "__main__":
    unittest.main()
