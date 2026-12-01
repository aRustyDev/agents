#!/usr/bin/env python3
"""Check the rendered roadmap, allocation links and compatibility coverage."""

import argparse
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

from publish_issues import Journal, PublicationError, read_manifest


@dataclass
class Cell:
    text: str = ""
    links: list = field(default_factory=list)


class Chapter(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.anchors = set()
        self.links = []
        self.content_links = []
        self.tables = []
        self.in_main = False
        self.table = self.row = self.cell = None
        self.feed(path.read_text(encoding="utf-8"))
        self.close()

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if attrs.get("id"):
            self.anchors.add(attrs["id"])
        if tag == "a" and attrs.get("name"):
            self.anchors.add(attrs["name"])
        href = attrs.get("href") if tag == "a" else None
        if href:
            self.links.append(href)
        if tag == "main":
            self.in_main = True
        if not self.in_main:
            return
        if tag == "table":
            self.table = []
            self.tables.append(self.table)
        elif tag == "tr" and self.table is not None:
            self.row = []
            self.table.append(self.row)
        elif tag in ("td", "th") and self.row is not None:
            self.cell = Cell()
            self.row.append(self.cell)
        if href:
            self.content_links.append(href)
            if self.cell is not None:
                self.cell.links.append(href)

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.text += data

    def handle_endtag(self, tag):
        if tag in ("td", "th"):
            self.cell = None
        elif tag == "tr":
            self.row = None
        elif tag == "table":
            self.table = None
        elif tag == "main":
            self.in_main = False


def required_chapters(plan):
    for filename in (
        "ROADMAP.md",
        "PLAN.md",
        "FEATURES.md",
        "CAPABILITIES.md",
        "docs/assessment.md",
        "docs/conversion-map.md",
        "docs/source-spec.md",
        "docs/telemetry.md",
        "docs/github-issues.md",
    ):
        yield Path(filename)
    for pattern in ("milestone/*.md", "phase/*/*.md"):
        yield from (path.relative_to(plan) for path in sorted(plan.glob(pattern)))


def local_links(book, source, links):
    for href in links:
        url = urlsplit(href)
        if url.scheme or url.netloc:
            continue
        path = unquote(url.path)
        base = book if path.startswith("/") else source.parent
        target = (base / path.lstrip("/")).resolve() if path else source
        if target.is_dir():
            target = target / "index.html"
        yield href, target, unquote(url.fragment)


def linked_work_ids(book, page, links, published):
    index = book / "docs/github-issues.html"
    work_ids = {
        anchor.upper()
        for _, target, anchor in local_links(book, page, links)
        if target == index and re.fullmatch(r"w-\d{3,}", anchor)
    }
    for href in links:
        issue_url = href.partition("#")[0].rstrip("/").lower()
        if issue_url in published:
            work_ids.add(published[issue_url])
    return work_ids


def check_inventory_row(item_id, plans, milestones, linked_phases, hubs):
    own = {path.parent.name for path in linked_phases if path.stem.startswith(item_id + "-")}
    allocation = milestones or plans
    if allocation and allocation.text.strip().casefold() == "deferred":
        return ["deferred item has a phase plan"] if linked_phases else []
    if not own:
        return [
            "active item needs a direct link to its own phase plan, or an explicit Deferred allocation"
        ]
    if plans and any(not path.stem.startswith(item_id + "-") for path in linked_phases):
        return ["plans column links to a different inventory item's phase"]
    if milestones:
        declared = {part.strip() for part in milestones.text.split(",")}
        return (
            [f"declared milestones {sorted(declared)} differ from linked phases {sorted(own)}"]
            if declared != own
            else []
        )
    # Older books name milestones in the plans column, sometimes alongside study notes.
    names = {part.strip().casefold() for part in re.split(r"[,·;]", plans.text)} if plans else set()
    return [
        f"missing phase plan for {hub}"
        for hub in sorted(hubs - own)
        if names.intersection({hub, hub.partition("-")[2].replace("-", " ")})
    ]


def inventory_links(plan, book, chapters, manifest, errors):
    inventory_targets = {}
    verify_rows = manifest and manifest.schema_version >= 2
    phase_pages = {
        book / path.relative_to(plan).with_suffix(".html") for path in plan.glob("phase/*/*.md")
    }
    hubs = {path.stem for path in plan.glob("milestone/*.md")}
    for inventory in ("FEATURES", "CAPABILITIES"):
        page = book / f"{inventory}.html"
        if page not in chapters:
            continue
        for table in chapters[page].tables:
            if not table:
                continue
            headings = [cell.text.strip().lower() for cell in table[0]]
            for row in table[1:]:
                if row and re.fullmatch(r"[FC]-\d{3,}", row[0].text.strip(), re.I):
                    key = (inventory, row[0].text.strip().lower())
                    columns = dict(zip(headings, row))  # noqa: B905
                    plans = next(
                        (cell for name, cell in columns.items() if name.endswith("plans")), None
                    )
                    links = (
                        plans.links
                        if plans and verify_rows
                        else [href for cell in row for href in cell.links]
                    )
                    targets = {target for _, target, _ in local_links(book, page, links)}
                    inventory_targets.setdefault(key, set()).update(targets)
                    if verify_rows:
                        errors.extend(
                            f"{inventory}.md: {key[1].upper()} {message}."
                            for message in check_inventory_row(
                                key[1],
                                plans,
                                columns.get("milestones"),
                                targets & phase_pages,
                                hubs,
                            )
                        )
    return inventory_targets


def check_allocations(plan, book, chapters, manifest, published):
    errors = []
    inventory_targets = inventory_links(plan, book, chapters, manifest, errors)

    assigned = {}
    if manifest:
        for work_id, draft in manifest.drafts.items():
            for phase in draft.phase_plans:
                assigned.setdefault(Path(phase), set()).add(work_id)
    existing = book / "docs/existing-work.html"
    for source in sorted(plan.glob("phase/*/*.md")):
        phase = source.relative_to(plan)
        item = re.match(r"([fc]-\d{3,})-", phase.stem)
        if not item:
            errors.append(f"{phase}: expected a stable inventory ID in the filename.")
            continue
        item_id = item[1]
        inventory = "FEATURES" if item_id.startswith("f-") else "CAPABILITIES"
        page = book / phase.with_suffix(".html")
        if page not in inventory_targets.get((inventory, item_id), set()):
            errors.append(f"{inventory}.md: {item_id.upper()} row needs a direct link to {phase}.")
        hub = book / "milestone" / (phase.parent.name + ".html")
        if hub not in chapters or not any(
            target == page for _, target, _ in local_links(book, hub, chapters[hub].content_links)
        ):
            errors.append(f"milestone/{hub.stem}.md: missing direct link to {phase}.")
        if page not in chapters:
            continue
        links = chapters[page].content_links
        targets = {(target, anchor) for _, target, anchor in local_links(book, page, links)}
        tracked = linked_work_ids(book, page, links, published)
        wanted = assigned.get(phase, set())
        for work_id in sorted(wanted - tracked):
            errors.append(f"{phase}: missing link to tracked work {work_id}.")
        if (
            not wanted
            and not tracked
            and not any(
                target == existing and re.fullmatch(r"issue-\d+", anchor)
                for target, anchor in targets
            )
            and not any(
                re.fullmatch(r"https://[^/]+/[^/]+/[^/]+/issues/[1-9]\d*/?", href) for href in links
            )
        ):
            errors.append(f"{phase}: missing tracked issue link.")
    return errors


def acceptance_entries(body):
    """Read individual Markdown list items under an Acceptance criteria heading."""
    active = False
    parts = []
    for line in body.splitlines():
        heading = re.match(r"^#{1,6}\s+(.+?)\s*#*\s*$", line)
        item = re.match(r"^\s*[-*+]\s+(?:\[[ xX]\]\s+)?(.+)", line)
        if heading or item or not line.strip():
            if parts:
                yield " ".join(parts)
                parts = []
            if heading:
                active = heading[1].casefold() == "acceptance criteria"
            elif active and item:
                parts = [re.sub(r"^\*\*(.+?)\*\*", r"\1", item[1])]
        elif parts:
            parts.append(line.strip())
    if parts:
        yield " ".join(parts)


def check_case(cells, work_ids, manifest):
    name = cells["acceptance case"].text.strip()
    expected = cells["expected result"].text.strip()
    if "case id" in cells:
        case_id = cells["case id"].text.strip()
        if not re.fullmatch(r"AC-\d{3,}", case_id):
            return ["needs a stable case ID such as AC-001"]
        name = f"{case_id} — {name}"
    errors = []
    for work_id in sorted(work_ids):
        for entry in acceptance_entries(manifest.drafts[work_id].body):
            # mdBook renders inline code spans as their visible text.
            text = re.sub(r"`([^`]+)`", r"\1", entry)
            label_and_steps, separator, result = text.rpartition(" Expected result. ")
            if separator and label_and_steps.startswith(name + ".") and result == expected:
                break
        else:
            errors.append(
                f"{work_id} acceptance criteria need case {name!r} with expected result {expected!r}"
            )
    return errors


def check_promises(book, chapters, manifest, published):
    page = book / "docs/source-spec.html"
    if page not in chapters or not manifest or manifest.schema_version < 2:
        return []
    columns = {"promise", "tracked issue", "acceptance case", "setup", "action", "expected result"}
    found = False
    errors = []
    for table in chapters[page].tables:
        if not table:
            continue
        headings = [cell.text.strip().lower() for cell in table[0]]
        if not columns.issubset(headings):
            continue
        found = True
        for number, row in enumerate(table[1:], 1):
            # A short row leaves missing cells for the validation below.
            cells = dict(zip(headings, row))  # noqa: B905
            required = columns | ({"case id"} if "case id" in headings else set())
            missing = sorted(
                name for name in required if name not in cells or not cells[name].text.strip()
            )
            if missing:
                errors.append(
                    f"docs/source-spec.md: compatibility row {number} lacks {', '.join(missing)}."
                )
            issue = cells.get("tracked issue")
            tracked = linked_work_ids(book, page, issue.links, published) if issue else set()
            if not tracked or tracked - manifest.drafts.keys():
                errors.append(
                    f"docs/source-spec.md: compatibility row {number} needs a tracked issue link to a manifest work ID."
                )
            elif not missing:
                errors.extend(
                    f"docs/source-spec.md: compatibility row {number} {message}."
                    for message in check_case(cells, tracked, manifest)
                )
    if not found:
        errors.append(
            "docs/source-spec.md: missing compatibility promise table with tracked issues and observable acceptance cases."
        )
    return errors


def check(plan, book):
    book = book.resolve()
    chapters = {path: Chapter(path) for path in sorted(book.rglob("*.html"))}
    if not chapters:
        return ["The output directory has no rendered HTML."]
    errors = []
    for source in required_chapters(plan):
        if book / source.with_suffix(".html") not in chapters:
            errors.append(f"Chapter {source} is missing from the rendered book.")
    checked_links = 0
    for source, chapter in chapters.items():
        for link, target, fragment in local_links(book, source, chapter.links):
            checked_links += 1
            location = source.relative_to(book)
            if not target.is_relative_to(book) or not target.is_file() or target.suffix == ".md":
                errors.append(f"{location}: {link} does not reach a rendered local target.")
            elif fragment and target in chapters and fragment not in chapters[target].anchors:
                errors.append(f"{location}: {link} has a missing rendered anchor.")
    path = plan / "docs/github-issues.json"
    published = {}
    try:
        manifest = read_manifest(path) if path.exists() else None
        if manifest and manifest.repository:
            journal = Journal(plan / ".github-issue-publication.json", manifest)
            published = {
                f"https://{manifest.repository}/issues/{number}": work_id
                for work_id, number in journal.issues.items()
                if number is not None
            }
    except PublicationError as error:
        errors.append(str(error))
        manifest = None
    errors.extend(check_allocations(plan, book, chapters, manifest, published))
    errors.extend(check_promises(book, chapters, manifest, published))
    if not errors:
        print(f"Verified {len(chapters)} HTML pages and {checked_links} local links and anchors.")
    return sorted(set(errors))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("book", type=Path)
    args = parser.parse_args()
    errors = check(args.plan, args.book)
    for error in errors:
        print(error)
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
