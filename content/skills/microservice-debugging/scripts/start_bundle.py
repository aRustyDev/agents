"""Reserve a fresh diagnosis directory and print its absolute path."""

import argparse
import os
from itertools import count
from pathlib import Path


def start_bundle(preferred: Path) -> Path:
    # Preserve the requested path through symlinks until reservation succeeds.
    preferred = Path(os.path.abspath(preferred.expanduser()))  # noqa: PTH100
    if not preferred.name:
        raise ValueError("Choose a named directory for the diagnosis.")

    preferred.parent.mkdir(parents=True, exist_ok=True)
    for number in count(1):
        destination = (
            preferred if number == 1 else preferred.with_name(f"{preferred.name}-{number}")
        )
        try:
            destination.mkdir()
        except FileExistsError:
            if (
                number > 1
                or destination.is_symlink()
                or not destination.is_dir()
                or any(destination.iterdir())
            ):
                continue

        # Exclusive creation arbitrates concurrent claims on an empty preferred directory.
        try:
            with (destination / "index.md").open("x", encoding="utf-8"):
                pass
        except FileExistsError:
            continue
        return destination.resolve()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("preferred", type=Path, help="Preferred directory for a fresh diagnosis")
    args = parser.parse_args()
    try:
        print(start_bundle(args.preferred))
    except (OSError, ValueError) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")
