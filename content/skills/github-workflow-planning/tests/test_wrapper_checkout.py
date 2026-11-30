"""Execute wrapper checkout guards around synthetic project commands."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


WORKFLOWS = Path(__file__).resolve().parents[1] / "assets" / "wrappers" / ".github" / "workflows"


def command_from_workflow(name):
    lines = (WORKFLOWS / f"{name}.yml").read_text().splitlines()
    step = next(i for i, line in enumerate(lines) if line.strip().startswith("- name: Verify source"))
    run = next(i for i in range(step + 1, len(lines)) if lines[i].strip() == "run: |")
    script = []
    for line in lines[run + 1:]:
        if line and not line.startswith("          "):
            break
        script.append(line[10:] if line else "")
    return "\n".join(script) + "\n"


class WrapperCheckoutTests(unittest.TestCase):
    def exercise(self, lane, initial, final):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            scripts = root / ".github" / "scripts" / "repo-init"
            scripts.mkdir(parents=True)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            (bin_dir / "git").write_text('#!/bin/sh\ncat "$CHECKOUT_STATE"\n')
            (bin_dir / "git").chmod(0o755)
            (scripts / f"{lane}.sh").write_text('printf "%s\\n" "$NEXT_SHA" > "$CHECKOUT_STATE"\n')
            state = root / "head"
            state.write_text(initial + "\n")
            env = {**os.environ, "PATH": str(bin_dir) + os.pathsep + os.environ["PATH"],
                   "EXPECTED_SHA": "a" * 40, "CHECKOUT_STATE": str(state), "NEXT_SHA": final}
            return subprocess.run(["bash", "-c", command_from_workflow(lane)],
                                  cwd=root, env=env, text=True, capture_output=True)

    def test_commands_cannot_report_success_after_changing_checkout(self):
        for lane in ("build", "security"):
            with self.subTest(lane=lane):
                self.assertEqual(self.exercise(lane, "a" * 40, "a" * 40).returncode, 0)
                self.assertNotEqual(self.exercise(lane, "b" * 40, "a" * 40).returncode, 0)
                self.assertNotEqual(self.exercise(lane, "a" * 40, "b" * 40).returncode, 0)


if __name__ == "__main__":
    unittest.main()
