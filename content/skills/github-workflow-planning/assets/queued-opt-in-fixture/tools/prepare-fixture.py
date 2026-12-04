#!/usr/bin/env python3
"""Copy the reviewed fixture and shipped product files into a local checkout."""
import argparse
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT.parents[2]
PRODUCT = {
    '.github/workflows/repo-init-stage.yml': SKILLS / 'github-workflow-planning/assets/stage/.github/workflows/repo-init-stage.yml',
    '.github/scripts/repo-init-stage.py': SKILLS / 'github-workflow-planning/assets/stage/.github/scripts/repo-init-stage.py',
    **{f'.github/scripts/repo-init-env/{name}': SKILLS / f'github-environment-planning/assets/scripts/{name}' for name in ('repo-opt-in.py', 'verify-artifact.py', 'verify-stage-artifact.py')},
}
FIXTURE = [
    '.github/workflows/fixture-holder.yml', '.github/workflows/fixture-producer.yml',
    *[f'.github/repo-init-stage/{name}' for name in ('authorize', 'deploy', 'integrate', 'verify-serving', 'record-evidence')],
]


def prepare(destination):
    destination = destination.resolve(strict=True)
    if not destination.is_dir() or not (destination / '.git').exists():
        raise ValueError('destination must be an existing dedicated Git checkout')
    files = {**PRODUCT, **{name: ROOT / name for name in FIXTURE}}
    # Do not overwrite even a dangling symlink or traverse a symlinked parent.
    for name, source in files.items():
        if not source.is_file():
            raise ValueError(f'missing source: {source}')
        path = destination / name
        if path.exists() or path.is_symlink():
            raise ValueError(f'destination already exists: {path}')
        for parent in path.parents:
            if parent == destination:
                break
            if parent.is_symlink():
                raise ValueError(f'symlinked destination parent: {parent}')
    for name, source in files.items():
        path = destination / name
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination', type=Path, help='dedicated local Git checkout')
    args = parser.parse_args()
    try:
        prepare(args.destination)
    except (ValueError, OSError) as exc:
        print(f'Fixture preparation blocked: {exc}', file=sys.stderr)
        return 1
    print('Prepared local fixture files; review the repository identity and complete diff before GitHub writes.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
