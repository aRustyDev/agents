"""Verify the pinned official OKF validator, execute it, and retain its report."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

from layout import PACKAGE
from sources import ROOT, write_json

COMMIT = "527e81aff55992be21507e97004286789126f88c"
SHA256 = "7f92df7d6a2118a5b7e5c388aa97de48f6ad31b942abc9e2fc7d344830661f49"
URL = f"https://raw.githubusercontent.com/open-knowledge-format/open-knowledge-format/{COMMIT}/skills/okf-generate/scripts/validate.py"
DEFAULT = PACKAGE / ".cache/validate-v03.py"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--validator", type=Path, default=Path(os.getenv("OKF_VALIDATOR", DEFAULT)))
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    validator = args.validator
    if args.fetch and not validator.exists():
        validator.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["curl", "-fLsS", "--max-time", "45", URL, "-o", str(validator)], check=True)
    if not validator.exists() or sha256(validator.read_bytes()).hexdigest() != SHA256:
        raise SystemExit(f"Missing or mismatched OKF v0.3 validator: {validator}. Use --fetch or OKF_VALIDATOR.")
    root = PACKAGE / "tests/pilot/docs/refs" if args.pilot else ROOT / "docs/refs"
    result = subprocess.run([sys.executable, str(validator.resolve()), str(root), "--json"],
                            cwd=ROOT, text=True, capture_output=True, check=False)
    if result.returncode not in {0, 1}:
        raise SystemExit(result.stderr.strip())
    report = json.loads(result.stdout)
    report.update(bundle="tests/pilot/docs/refs" if args.pilot else "docs/refs", validator_commit=COMMIT, validator_sha256=SHA256)
    output = args.output or ROOT / "docs/reports" / ("pilot-okf.json" if args.pilot else "okf.json")
    write_json(output, report)
    print(f"OKF {report['okf_version']}: {report['errors']} errors, {report['warnings']} warnings, {report['info']} info")
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
