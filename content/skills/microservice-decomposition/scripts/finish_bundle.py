"""Publish v1 discovery metadata for a completed service-seams bundle."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

# A staged skill carries the validator beside this script. Suite source shares it.
SCRIPTS = Path(__file__).resolve().parent
if not (SCRIPTS / "validate_bundle.py").is_file():
    sys.path.insert(0, str(SCRIPTS.parents[2] / "shared"))

from validate_bundle import validate_bundle, validate_manifest


def finish_bundle(root, application_id, environment, inputs, pages, refresh=False):
    root = root.expanduser().resolve()
    manifest = {
        "schema_version": 1,
        "kind": "seams",
        "application_id": application_id,
        "environment": environment,
        "inputs": inputs,
        "artifacts": ["index.md", *pages],
    }
    validate_manifest(root, manifest)
    path = root / "bundle.json"
    if refresh:
        previous = validate_bundle(root)
        if any(previous[key] != manifest[key] for key in ("kind", "application_id", "environment")):
            raise ValueError(f"{path}: refresh must keep the bundle identity")

    with tempfile.TemporaryDirectory(dir=root, prefix=".bundle-") as tmp:
        staged = Path(tmp) / "bundle.json"
        staged.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        if refresh:
            staged.replace(path)
        else:
            # Publish a complete manifest without replacing an existing file.
            path.hardlink_to(staged)
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path, help="Bundle directory")
    parser.add_argument("--application-id", required=True, help="Application anchor from the index")
    parser.add_argument("--environment", required=True, help="Environment slug")
    parser.add_argument("--input", action="append", default=[], help="Relative source path or URL, repeatable")
    parser.add_argument("--page", action="append", required=True, help="Generated page listed in the index, repeatable")
    parser.add_argument("--refresh", action="store_true", help="Update the manifest of a previously validated v1 bundle")
    args = parser.parse_args()
    try:
        print(finish_bundle(args.bundle, args.application_id, args.environment, args.input, args.page, args.refresh))
    except (OSError, RuntimeError, ValueError) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")
