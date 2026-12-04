"""Verify local links and record coverage in the planning handoff fixtures."""

import argparse
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit


ANCHOR = re.compile(r"""<a\s+id=["']([\w-]+)["']\s*>""")
DESTINATION = r"(?:<(?P<angle>[^>\n]+)>|(?P<path>[^\s()]+))"
LINK = re.compile(
    rf"(?<!!)\[(?P<label>[^\]\n]+)\](?:\(\s*{DESTINATION}\s*\)|\[(?P<reference>[^\]\n]*)\])"
)
REFERENCE = re.compile(rf"^[ \t]{{0,3}}\[(?P<label>[^\]\n]+)\]:[ \t]*{DESTINATION}", re.MULTILINE)
HEADING = re.compile(r"^(#{1,6})[ \t]+(.+)$", re.MULTILINE)


def index(path):
    return (path / "index.md" if path.is_dir() else path).resolve(strict=True)


class HtmlIds(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        self.ids.update(value for name, value in attrs if name == "id" and value)


def addressable_sections(path):
    contents = path.read_text(encoding="utf-8")
    parser = HtmlIds()
    parser.feed(contents)
    anchors = parser.ids
    for _, heading in HEADING.findall(contents):
        slug = re.sub(r"[^\w\s-]", "", heading.strip().lower())
        anchors.add(re.sub(r"\s", "-", slug))
    return anchors


def reference_key(label):
    return " ".join(label.casefold().split())


def local_links(markdown, page):
    references = {}
    for match in REFERENCE.finditer(page.read_text(encoding="utf-8")):
        references.setdefault(reference_key(match["label"]), match["angle"] or match["path"])
    for match in LINK.finditer(markdown):
        destination = match["angle"] or match["path"]
        if match["reference"] is not None:
            label = match["reference"] or match["label"]
            destination = references.get(reference_key(label))
            if destination is None:
                raise ValueError(f"{page}: missing link definition for {label!r}")
        link = urlsplit(destination)
        if link.scheme or link.netloc:
            continue
        if link.path.startswith("/"):
            raise ValueError(f"{page}: use a relative link for {destination}")
        target = (page.parent / unquote(link.path)).resolve() if link.path else page
        if not target.is_file():
            raise ValueError(f"{page}: {destination} resolves to missing {target}")
        fragment = unquote(link.fragment)
        if fragment and fragment not in addressable_sections(target):
            raise ValueError(f"{page}: {destination} has no matching anchor or section")
        yield target, fragment


def record_sections(markdown, prefixes):
    anchors = list(ANCHOR.finditer(markdown))
    records = {}
    for position, anchor in enumerate(anchors):
        name = anchor[1]
        if name.split("-", 1)[0] not in prefixes:
            continue
        if name in records:
            raise ValueError(f"Duplicate record ID {name}")
        end = anchors[position + 1].start() if position + 1 < len(anchors) else len(markdown)
        section = markdown[anchor.end():end]
        headings = HEADING.finditer(section)
        title = next(headings, None)
        if title:
            following = next((heading for heading in headings if len(heading[1]) <= len(title[1])), None)
            if following:
                section = section[:following.start()]
        records[name] = section
    return records


def check(bundle, sources):
    page = index(bundle)
    sources = {index(path) for path in sources}
    manifest = json.loads((page.parent / "bundle.json").read_text(encoding="utf-8"))
    source_inputs = {
        (page.parent / path).resolve() for path in manifest["inputs"] if not urlsplit(path).scheme
    }
    if not sources <= source_inputs:
        raise ValueError(f"Manifest omits source inputs: {sources - source_inputs}")
    markdown = page.read_text(encoding="utf-8")
    links = set(local_links(markdown, page))
    if manifest["kind"] == "plan":
        tasks = record_sections(markdown, {"task"})
        if not tasks:
            raise ValueError("Plan has no anchored tasks")
        for name, section in tasks.items():
            if not any(path in sources for path, _ in local_links(section, page)):
                raise ValueError(f"{name} omits an upstream record or source citation")
        print(f"PASS source citations for {len(tasks)} tasks")
        requirement_ids = {
            source: {anchor for anchor in ANCHOR.findall(source.read_text(encoding="utf-8"))
                     if anchor.startswith(("req-", "dec-"))}
            for source in sources
        }
        gates = record_sections(markdown, {"gate"})
        for name, section in gates.items():
            if not any(path in requirement_ids
                       and (not requirement_ids[path] or fragment in requirement_ids[path])
                       for path, fragment in local_links(section, page)):
                raise ValueError(f"{name} omits a direct upstream requirement or decision citation")
        print(f"PASS direct requirement or decision citations for {len(gates)} gates")
    elif manifest["kind"] == "roadmap":
        milestones = record_sections(markdown, {"mil"})
        if not milestones:
            raise ValueError("Roadmap has no anchored milestones")
        membership = {
            link for section in milestones.values() for link in local_links(section, page)
        }
        for source in sources:
            records = record_sections(source.read_text(encoding="utf-8"), {"task", "gate"})
            missing = {(source, name) for name in records} - membership
            if missing:
                names = ", ".join(sorted(name for _, name in missing))
                raise ValueError(f"Milestones omit records from {source}: {names}")
        print(f"PASS task and gate coverage in {len(milestones)} milestones")
    else:
        raise ValueError(f"Expected a planning output, got {manifest['kind']}")
    print(f"PASS {len(links)} local links reach existing files and record anchors or sections")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("sources", nargs="+", type=Path)
    args = parser.parse_args()
    try:
        check(args.bundle, args.sources)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"FAIL {error}\n")
