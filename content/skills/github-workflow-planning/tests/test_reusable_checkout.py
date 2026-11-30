"""Exercise checkout checks in the reusable matrix workflow's shell steps."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


WORKFLOW = Path(__file__).resolve().parents[1] / "assets/example/.github/workflows/reusable-test.yml"


def step_script(name):
    lines = WORKFLOW.read_text().splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == f"- name: {name}")
    run = next(i for i in range(start + 1, len(lines)) if lines[i].strip() == "run: |")
    script = []
    for line in lines[run + 1:]:
        if line and not line.startswith("          "):
            break
        script.append(line[10:] if line else "")
    return "\n".join(script) + "\n"


class ReusableCheckoutTests(unittest.TestCase):
    def test_command_and_record_require_same_checkout(self):
        for initial, after_command, before_record, should_pass in (
            ("a", "a", "a", True),
            ("b", "a", "a", False),
            ("a", "b", "b", False),
            ("a", "a", "b", False),
        ):
            with self.subTest(initial=initial, after_command=after_command, before_record=before_record):
                with tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    bin_dir = root / "bin"
                    bin_dir.mkdir()
                    git = bin_dir / "git"
                    git.write_text('#!/bin/sh\ncat "$CHECKOUT_STATE"\n')
                    git.chmod(0o755)
                    (bin_dir / "python").symlink_to(sys.executable)
                    state = root / "head"
                    state.write_text(initial * 40 + "\n")
                    env = {**os.environ, "PATH": str(bin_dir) + os.pathsep + os.environ["PATH"],
                           "CHECKOUT_STATE": str(state), "GITHUB_SHA": "a" * 40,
                           "GITHUB_RUN_ID": "1", "GITHUB_RUN_ATTEMPT": "2", "CELL": "linux",
                           "TEST_COMMAND": 'printf "%s\\n" "$NEXT_SHA" > "$CHECKOUT_STATE"',
                           "NEXT_SHA": after_command * 40}
                    command = subprocess.run(["bash", "-c", step_script("Verify checkout and run command")],
                                             cwd=root, env=env, text=True, capture_output=True)
                    if command.returncode == 0:
                        state.write_text(before_record * 40 + "\n")
                        record = subprocess.run(["bash", "-c", step_script("Record successful cell")],
                                                cwd=root, env=env, text=True, capture_output=True)
                        passed = record.returncode == 0
                    else:
                        passed = False
                    self.assertEqual(passed, should_pass)
                    self.assertEqual((root / "cell.json").exists(), should_pass)
                    if should_pass:
                        evidence = json.loads((root / "cell.json").read_text())
                        self.assertEqual((evidence["tested_sha"], evidence["attempt"]), ("a" * 40, "2"))


if __name__ == "__main__":
    unittest.main()
