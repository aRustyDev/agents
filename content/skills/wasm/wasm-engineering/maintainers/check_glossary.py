#!/usr/bin/env python3
"""Check glossary links and print their matching body lines as JSON."""

import json
from pathlib import Path
import re
import sys
import unicodedata


REFS = Path(__file__).resolve().parents[1] / "docs" / "refs"
GLOSSARY = REFS / "guides" / "glossary.md"
ROW = re.compile(r"^\| [^|]*`([a-z][a-z0-9-]*)` \| [^|]+ \| ([^|]+) \|$")
LINK = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
FRONTMATTER = re.compile(r"\A---\n.*?\n---\n", re.S)


def body(path):
    return FRONTMATTER.sub("", path.read_text(encoding="utf-8"), count=1)


def normalize(phrase):
    return unicodedata.normalize("NFKC", phrase.replace("`", "")).casefold()


def inventory():
    occurrences = {}
    for row in body(GLOSSARY).splitlines():
        sense = ROW.fullmatch(row)
        if not sense:
            continue
        identifier, occurrence_cell = sense.groups()
        if identifier in occurrences:
            raise ValueError(f"duplicate sense ID {identifier}")
        occurrences[identifier] = []
        for phrase, link in LINK.findall(occurrence_cell):
            target = (GLOSSARY.parent / link).resolve()
            label = target.relative_to(REFS).as_posix()
            lines = [index for index, line in enumerate(body(target).splitlines(), 1)
                     if not line.startswith("[^") and normalize(phrase) in normalize(line)]
            if not lines:
                raise ValueError(f"{identifier}: {phrase!r} is missing from {label}")
            occurrences[identifier].append({"path": label, "phrase": phrase.strip("`"),
                                            "body_lines": lines})
        if not occurrences[identifier]:
            raise ValueError(f"{identifier}: expected at least one linked occurrence")
    if not occurrences:
        raise ValueError("no glossary senses found")
    return occurrences


if __name__ == "__main__":
    try:
        print(json.dumps(inventory(), indent=2, sort_keys=True, ensure_ascii=False))
    except (OSError, ValueError) as error:
        sys.exit(f"glossary check: {error}")
