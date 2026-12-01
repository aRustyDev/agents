#!/usr/bin/env python3
"""Check the rendered roadmap, allocation links and compatibility coverage."""

import argparse
import json
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass, field
from html.parser import HTMLParser
from importlib import import_module
from pathlib import Path
from urllib.parse import unquote, urlsplit

from publish_issues import Journal, PublicationError, read_manifest

HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
VOID_ELEMENTS = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}


def visible_text(text):
    return " ".join(text.split())


@dataclass
class RenderedText:
    text: str = ""
    literals: list = field(default_factory=list)

    def append(self, data, in_code):
        start = len(self.text)
        self.text += data
        if in_code:
            self.literals.append((start, len(self.text)))

    def wording(self):
        # Normalize prose between code spans, including across inline formatting.
        parts = []
        previous = 0
        for start, end in self.literals:
            parts.extend((re.sub(r"\s+", " ", self.text[previous:start]), self.text[start:end]))
            previous = end
        parts.append(re.sub(r"\s+", " ", self.text[previous:]))
        parts[0] = parts[0].lstrip()
        parts[-1] = parts[-1].rstrip()
        return "".join(parts)


@dataclass
class Cell(RenderedText):
    links: list = field(default_factory=list)
    link_spans: list = field(default_factory=list)


class Chapter(HTMLParser):
    def __init__(self, path, *, issue=False):
        super().__init__()
        self.issue = issue
        self.title = ""
        self.heading = None
        self.acceptance_level = 0
        self.items = []
        self.criteria = set()
        self.ignored = []
        self.anchors = set()
        self.links = []
        self.content_links = []
        self.tables = []
        self.in_main = False
        self.code_depth = 0
        self.cell_link = None
        self.table = self.row = self.cell = None
        self.feed(path.read_text(encoding="utf-8"))
        self.close()

    def ignore_subtree(self, tag, attrs):
        # Keep hidden text out of both sides of the comparison. Quoted examples
        # and code blocks in an issue cannot introduce an acceptance section.
        if self.ignored:
            if tag == self.ignored[-1]:
                self.ignored.append(tag)
            return True
        hidden = "hidden" in attrs or attrs.get("aria-hidden") == "true"
        if (
            hidden
            or tag in {"script", "style", "template"}
            or (self.issue and tag in {"pre", "blockquote"})
        ):
            if tag not in VOID_ELEMENTS:
                self.ignored.append(tag)
            return True
        return False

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
        if not self.in_main or self.ignore_subtree(tag, attrs):
            return
        if tag == "code":
            self.code_depth += 1
        self.start_text(tag)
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
                self.cell_link = (len(self.cell.text), href)

    def start_text(self, tag):
        if tag in HEADINGS:
            self.heading = []
            if int(tag[1]) <= self.acceptance_level:
                self.acceptance_level = 0
        elif tag == "li" and self.acceptance_level:
            self.items.append(RenderedText())
        elif tag in {"p", "br"}:
            self.handle_data("\n" if tag == "br" else " ")

    def handle_data(self, data):
        if self.ignored or not self.in_main:
            return
        if self.heading is not None:
            self.heading.append(data)
        if self.items:
            self.items[-1].append(data, self.code_depth)
        if self.cell is not None:
            self.cell.append(data, self.code_depth)

    def handle_endtag(self, tag):
        if self.ignored:
            if self.ignored[-1] == tag:
                self.ignored.pop()
            return
        if tag == "code" and self.code_depth:
            self.code_depth -= 1
        if tag == "a" and self.cell is not None and self.cell_link is not None:
            start, href = self.cell_link
            self.cell.link_spans.append((start, len(self.cell.text), href))
            self.cell_link = None
        if tag in HEADINGS and self.heading is not None:
            heading = visible_text("".join(self.heading))
            if tag == "h1" and not self.title:
                self.title = heading
            if self.issue and heading.casefold() == "acceptance criteria":
                self.acceptance_level = int(tag[1])
            self.heading = None
        elif tag == "li" and self.items:
            self.criteria.add(self.items.pop().wording())
        if tag in ("td", "th"):
            self.cell = None
            self.cell_link = None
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


def milestone_aliases(plan, book, chapters):
    aliases = {}
    for source in plan.glob("milestone/*.md"):
        slug = source.stem
        chapter = chapters.get(book / "milestone" / (slug + ".html"))
        title = chapter.title.casefold() if chapter else ""
        title = re.sub(r"^\d+\s*[·:\u2013\u2014-]\s*", "", title).removesuffix(" milestone")
        names = {slug, slug.partition("-")[2].replace("-", " "), title}
        for name in names - {""}:
            aliases.setdefault(name, set()).add(slug)
    return aliases


def legacy_allocation_errors(plans, aliases, phase_links, own):
    # Mask notes without moving the offsets of the remaining visible link labels.
    text = plans.text
    while re.search(r"\([^()]*\)", text):
        text = re.sub(r"\([^()]*\)", lambda match: " " * len(match[0]), text)
    declared = set()
    errors = []
    for match in re.finditer(r"[^,;·\n]+", text):
        label = re.split(r"\s+[\u2013\u2014-]\s+|[.:]", match[0], maxsplit=1)[0]
        name = label.strip().casefold()
        candidates = aliases.get(name, set())
        if name in candidates:
            candidates = {name}  # An explicit directory slug is already unique.
        if len(candidates) > 1:
            start = match.start() + len(label) - len(label.lstrip())
            end = match.start() + len(label.rstrip())
            candidates = {
                phase_links[href].parent.name
                for left, right, href in plans.link_spans
                if left <= start and end <= right and href in phase_links
            } & candidates
            if len(candidates) != 1:
                errors.append(f"ambiguous milestone {name!r}, use its numbered slug or phase link")
                continue
        declared.update(candidates)
    return errors + [f"missing phase plan for {hub}" for hub in sorted(declared - own)]


def check_inventory_row(item_id, plans, milestones, phase_links, aliases):
    linked_phases = phase_links.values()
    own = {path.parent.name for path in linked_phases if path.stem.startswith(item_id + "-")}
    allocation = milestones or plans
    if allocation and allocation.text.strip().casefold() == "deferred":
        return ["deferred item has a phase plan"] if phase_links else []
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
    return legacy_allocation_errors(plans, aliases, phase_links, own) if plans else []


def inventory_links(plan, book, chapters, manifest, errors):
    inventory_targets = {}
    verify_rows = manifest and manifest.schema_version >= 2
    phase_pages = {
        book / path.relative_to(plan).with_suffix(".html") for path in plan.glob("phase/*/*.md")
    }
    aliases = milestone_aliases(plan, book, chapters)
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
                    targets = {href: target for href, target, _ in local_links(book, page, links)}
                    inventory_targets.setdefault(key, set()).update(targets.values())
                    if verify_rows:
                        errors.extend(
                            f"{inventory}.md: {key[1].upper()} {message}."
                            for message in check_inventory_row(
                                key[1],
                                plans,
                                columns.get("milestones"),
                                {
                                    href: path
                                    for href, path in targets.items()
                                    if path in phase_pages
                                },
                                aliases,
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


def smart_punctuation(plan):
    """Read only the rendering option shared with the isolated issue book."""
    path = ("output", "html", "smart-punctuation")
    value = None
    config = plan / "book.toml"
    if config.exists():
        for module in ("tomllib", "tomli", "pip._vendor.tomli"):
            try:
                toml = import_module(module)
                break
            except ModuleNotFoundError:
                continue
        else:
            raise PublicationError("Reading book.toml on Python 3.9/3.10 requires tomli.")
        settings = toml.loads(config.read_text(encoding="utf-8"))
        value = settings.get("output", {}).get("html", {}).get("smart-punctuation")
    # mdBook accepts JSON overrides at a leaf or any enclosing table. Extract
    # just this boolean, including when the enclosing table resets it to default.
    for key, raw in os.environ.items():
        if not key.startswith("MDBOOK_"):
            continue
        parts = tuple(key[7:].lower().replace("__", ".").replace("_", "-").split("."))
        if parts != path[: len(parts)]:
            continue
        value = json.loads(raw)
        for name in path[len(parts) :]:
            value = value.get(name) if isinstance(value, dict) else None
    if value is not None and not isinstance(value, bool):
        raise PublicationError("output.html.smart-punctuation must be a boolean.")
    return value


def render_issue_criteria(plan, manifest, work_ids):
    """Render the referenced Markdown bodies together using the book's Markdown engine."""
    with tempfile.TemporaryDirectory(prefix="roadmap-criteria-") as temporary:
        root = Path(temporary)
        src = root / "src"
        src.mkdir()
        smart = smart_punctuation(plan)
        config = "[build]\nuse-default-preprocessors = false\ncreate-missing = false\n"
        if smart is not None:
            config += f"[output.html]\nsmart-punctuation = {json.dumps(smart)}\n"
        (root / "book.toml").write_text(
            config,
            encoding="utf-8",
        )
        summary = []
        for work_id in sorted(work_ids):
            (src / f"{work_id}.md").write_text(manifest.drafts[work_id].body, encoding="utf-8")
            summary.append(f"- [{work_id}]({work_id}.md)")
        (src / "SUMMARY.md").write_text("# Summary\n\n" + "\n".join(summary), encoding="utf-8")
        # Issue Markdown is literal GitHub content. Run no configured preprocessors or includes.
        result = subprocess.run(
            ["mdbook", "build"],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=120,
            env={key: value for key, value in os.environ.items() if not key.startswith("MDBOOK_")},
            check=False,
        )
        if result.returncode:
            raise PublicationError(
                f"mdBook failed to render issue acceptance criteria: {result.stderr.strip()}"
            )
        return {
            work_id: Chapter(root / "book" / f"{work_id}.html", issue=True).criteria
            for work_id in work_ids
        }


def check_case(cells, work_ids, criteria):
    name = cells["acceptance case"].wording()
    if "case id" in cells:
        case_id = cells["case id"].text.strip()
        if not re.fullmatch(r"AC-\d{3,}", case_id):
            return ["needs a stable case ID such as AC-001"]
        name = f"{case_id} — {name}"
    steps = [name, cells["setup"].wording(), cells["action"].wording()]
    sentences = [step if step.endswith((".", "!", "?")) else step + "." for step in steps]
    entry = " ".join([*sentences, "Expected result.", cells["expected result"].wording()])
    return [
        f"{work_id} acceptance criteria need case {name!r} with the table's setup, action and expected result in one item."
        for work_id in sorted(work_ids)
        if entry not in criteria[work_id]
    ]


def check_issue_criteria(plan, cases, manifest):
    if not cases:
        return []
    work_ids = {work_id for _, _, tracked in cases for work_id in tracked}
    try:
        criteria = render_issue_criteria(plan, manifest, work_ids)
    except (OSError, ValueError, subprocess.TimeoutExpired, PublicationError) as error:
        return [f"Cannot check issue acceptance criteria: {error}"]
    return [
        f"docs/source-spec.md: compatibility row {number} {message}"
        for number, cells, tracked in cases
        for message in check_case(cells, tracked, criteria)
    ]


def check_promises(plan, book, chapters, manifest, published):
    page = book / "docs/source-spec.html"
    if page not in chapters or not manifest or manifest.schema_version < 2:
        return []
    columns = {"promise", "tracked issue", "acceptance case", "setup", "action", "expected result"}
    found = False
    errors = []
    cases = []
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
                cases.append((number, cells, tracked))
    if not found:
        errors.append(
            "docs/source-spec.md: missing compatibility promise table with tracked issues and observable acceptance cases."
        )
    errors.extend(check_issue_criteria(plan, cases, manifest))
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
    errors.extend(check_promises(plan, book, chapters, manifest, published))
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
