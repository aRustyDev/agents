# /// script
# requires-python = ">=3.10"
# dependencies = ["playwright==1.58.0"]
# ///
"""Run the Document Search regression, or check an existing Indexer fixture bundle."""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from playwright.sync_api import Error as BrowserError, sync_playwright


HERE = Path(__file__).resolve().parent
WIDTHS = (1440, 420)
PROMPT = (
    f"Read and follow {HERE.parents[1] / 'SKILL.md'} on application.md. "
    "Use that exact skill file and the resources beside it for this run. "
    "Generate the full production bundle in the bundle directory of this workspace. "
    "Use the default diagram style. Use application.md as the sole application evidence."
)

# Predicates are scoped to one visibly labeled condition of one named service.
# The alternative terms accommodate compact node labels and prose in a keyed table.
HEARTBEAT = r"heartbeat|heart beat"
ADVANCES = r"advanc|tick|progress|emit|increment|continu|fresh|puls|updat"
AVAILABLE = r"usab|reachab|availab|accessib|connect|healthy|writab|valid|operational|work(?:s|ing)"
CRITERIA = {
    "ingestion": {
        "healthy": [HEARTBEAT, r"event[\s-]*loop", ADVANCES],
        "ready": [r"document\s+(?:store|storage|database)|canonical\s+stor", r"outbox", AVAILABLE],
    },
    "indexer": {
        "healthy": [HEARTBEAT, r"(?:local|worker|index(?:er|ing)?)\s+(?:\w+[\s-]+)?loop|loop[\s-]+heartbeat",
                    ADVANCES, r"idle|no (?:work|messages)", r"credential|search_index_write",
                    r"wait|absen|missing|unavailable|without|pending"],
        "ready": [r"\bsearch_index_write\b", r"subscription|subscribed", r"(?:search|index)\s+(?:store|storage|database)",
                  AVAILABLE, r"poll|consum", r"paus|stop|suspend", r"resum|restart|recommenc"],
    },
}


def has(text, pattern):
    return re.search(pattern, text, flags=re.I) is not None


def missing_facts(pair, expected):
    missing = []
    for field, facts in expected.items():
        text = pair[field]
        missing.extend(f"{field} /{fact}/" for fact in facts if not has(text, fact))
        if field == "ready":
            # OR is legitimate in the loss clause, but each positive prerequisite is mandatory.
            gate = re.split(r"\b(?:paus\w*|stop\w*|suspend\w*|on loss|if any)\b", text, maxsplit=1, flags=re.I)[0]
            if has(gate, r"\bor\b|\b(?:unreachable|unusable|unavailable|invalid|not (?:required|reachable|usable))\b"):
                missing.append("ready must require all prerequisites together")
    return missing


def check_deployment(page, path):
    page.goto(path.as_uri(), wait_until="load")
    script = (HERE / "visible-criteria.js").read_text(encoding="utf-8")
    failures = []
    for width in WIDTHS:
        page.set_viewport_size({"width": width, "height": 950})
        if not any(svg.is_visible() for svg in page.locator("svg[role=img]").all()):
            failures.append(f"{width}px: missing visible deployment SVG")
            continue
        observed = page.evaluate(script)
        for service, expected in CRITERIA.items():
            if service not in observed["nodes"]:
                failures.append(f"{width}px {service}: missing visible service in the deployment SVG")
                continue
            matches = [missing_facts(pair, expected) for pair in observed["pairs"] if pair["service"] == service]
            if not matches:
                failures.append(f"{width}px {service}: no visible service-scoped Healthy / Ready pair")
            elif all(matches):
                closest = min(matches, key=len)
                failures.append(f"{width}px {service}: " + ", ".join(closest))
            else:
                print(f"PASS {width}px {service} Healthy and Ready")
    return failures


# Each tuple describes the target column, the actual write path, and its owner.
# Principal names are fixture facts. The fixture does not name a document-store principal.
WRITERS = {
    "canonical document": (
        r"(?:canonical|original|source).*(?:document|bytes)|\bdocuments?\b(?!\.accepted)",
        [r"upload|ingest", r"stor(?:e|es|ing)|persist|writ|sav|insert|commit|creat"],
        r"\bingestion\b"),
    "outbox entry": (
        r"\boutbox\b", [r"upload|ingest", r"insert|append|record|writ|enqueue|commit|creat|persist"],
        r"\bingestion\b"),
    "accepted-event publication": (
        r"documents\.accepted|accepted.event|event.*(?:channel|topic|broker)|broker|message channel",
        [r"outbox|relay", r"publish|emit|send"],
        r"\bingestion\b"),
    "derived search upsert": (
        r"(?:derived|search|index).*(?:record|index|projection|store)|^search index$",
        [r"event|deliver|consum|index", r"upsert|writ|updat|persist"],
        r"\bindexer\b"),
}


def ownership_rows(markdown):
    """Read the inventory template's data, write-path and owner columns in any order."""
    markdown = re.sub(r"<!--.*?-->", "", markdown, flags=re.S)
    columns = None
    for line in markdown.splitlines():
        if "|" not in line:
            columns = None
            continue
        line = re.sub(r"\[([^]]+)\]\([^)]+\)", r"\1", line)
        cells = [cell.strip(" \x60") for cell in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
        if all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells):
            continue
        def column(pattern):
            return next((i for i, cell in enumerate(cells) if has(cell, pattern)), None)

        header = (column(r"\bdata(?:\s*set)?\b|resource|target|state|store"),
                  column(r"write paths?|trigger|mutation|write operation"),
                  column(r"\bowners?\b|ownership|owning|accountable|writing service"))
        if None not in header and len(set(header)) == 3 and columns is None:
            columns = header
        elif columns is not None and len(cells) > max(columns):
            target, action, owner = (cells[i] for i in columns)
            yield target, action, owner, " ".join(cells)


def check_inventory(path):
    rows = list(ownership_rows(path.read_text(encoding="utf-8")))
    failures = []
    for name, (dataset, actions, owner) in WRITERS.items():
        candidates = [record for target, action, who, record in rows
                      if has(target, dataset) and has(who, owner) and all(has(action, verb) for verb in actions)]
        principal = {"accepted-event publication": "ingest-writer", "derived search upsert": "index-writer"}.get(name)
        if principal:
            candidates = [record for record in candidates if has(record, rf"\b{principal}\b")]
        if name == "accepted-event publication":
            candidates = [record for record in candidates if has(record, r"document\.accepted\.v1|documents\.accepted")]
        if candidates:
            print(f"PASS writer: {name}")
        else:
            failures.append(f"inventory: missing or misattributed {name} write path")
    # An acknowledgement settles broker delivery. It can share a row with the upsert.
    write = r"(?:write|upsert|commit)"
    after = rf"ack\w*[^.;→]*?\b(?:after|follows|once)\b[^.;→]*?{write}|{write}[^.;→]*?(?:then|before|→)[^.;→]*?\back"
    premature = rf"ack\w*[^.;→]*?\bbefore\b[^.;→]*?{write}"
    ack = any(has(owner, r"\bindexer\b|\bconsumer\b") and has(record, r"\bindexer-reader\b")
              and has(record, after) and not has(record, premature) for _, _, owner, record in rows)
    if ack:
        print("PASS broker settlement after successful write")
    else:
        failures.append("inventory: missing Indexer acknowledgement after successful index write")
    return failures


BUILD = HERE.parents[1] / "scripts" / "build_bundle.py"
VALIDATE = HERE.parents[1] / "scripts" / "validate_bundle.py"
# Distinct probes exercise escaping, inline code punctuation, and swapped bindings.
EDITED_CELLS = {
    "healthy": (r"The local loop heartbeat ticks while idle or waiting for `SEARCH_INDEX_WRITE`. "
                r"Health probe <C\|D> & progress."),
    "ready": (r"Poll with usable `SEARCH_INDEX_WRITE` and a reachable broker subscription "
              r"and index store. Pause on loss & resume after recovery. Build probe <A\|B>."),
}


def field_row(markdown, field):
    key = f"svc-indexer.{field}"
    pattern = (rf"(?m)^[ \t]*\|[ \t]*{field.title()}[ \t]*<!-- seam:{re.escape(key)}[ \t]+"
               r"(?P<views>[^<>\r\n]+?)[ \t]*-->[ \t]*\|(?P<cell>(?:\\\||[^|\r\n])*)\|")
    rows = list(re.finditer(pattern, markdown))
    if len(rows) != 1:
        raise ValueError(f"Expected one marked {key} row. See references/diagram-output.md for existing bundles.")
    if not all(re.fullmatch(r"[\w.-]+\.html", name) for name in rows[0]["views"].split()):
        raise ValueError(f"Invalid view name in {key}")
    return rows[0]


def display_text(cell):
    text = re.sub(r"\x60([^\x60]+)\x60", r"\1", cell.replace(r"\|", "|"))
    return " ".join(text.split())


def snapshot(root):
    return {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def criterion_text(text):
    # The visibility reader joins separate DOM text nodes with spaces. The bound
    # span itself is checked against the authored text before this comparison.
    return re.sub(r"\s+([.,!?;:)\]}])", r"\1", " ".join(text.split()))


def check_bound_text(page, folder, field, views, expected):
    key = f"svc-indexer.{field}"
    indexing_blueprint = False
    companions = {}
    for name in views:
        page.goto((folder / name).as_uri(), wait_until="load")
        companions[name] = page.locator(f'span[data-seam-field]:not([data-seam-field="{key}"])').evaluate_all(
            "els => els.map(el => el.outerHTML)"
        )
        if name.startswith("blueprint-"):
            drawing = " ".join(page.locator("svg text").all_text_contents())
            indexing_blueprint |= has(drawing, r"upsert|index write|projection") and has(drawing, r"\back\b|acknowledg")
        spans = page.locator(f'span[data-seam-field="{key}"]').all()
        if not spans:
            raise ValueError(f"{name}: missing bound span for {key}")
        for width in WIDTHS:
            page.set_viewport_size({"width": width, "height": 950})
            for span in spans:
                span.scroll_into_view_if_needed(timeout=3000)
                visible = span.evaluate("""el => el.checkVisibility({opacityProperty: true, visibilityProperty: true})
                    && [...el.getClientRects()].some(r => el.contains(document.elementFromPoint(
                        r.left + r.width / 2, r.top + r.height / 2)))""")
                if not visible or " ".join(span.inner_text().split()) != expected:
                    raise ValueError(f"{width}px {name}: visible {key} text does not match index.md")
            if name == "deployment.html":
                pairs = page.evaluate((HERE / "visible-criteria.js").read_text(encoding="utf-8"))
                if not any(p["service"] == "indexer" and criterion_text(expected) in criterion_text(p[field])
                           for p in pairs["pairs"]):
                    raise ValueError(f"{width}px: bound text is outside the Indexer's {field.title()} criterion")
    if "deployment.html" not in views or not indexing_blueprint:
        raise ValueError(f"{key} must bind the deployment page and the blueprint showing upsert and acknowledgement")
    return companions


def check_rebuild(page, bundle, field):
    # All edits and both build commands operate on an isolated copy.
    with tempfile.TemporaryDirectory(prefix="indexer-rebuild-") as tmp:
        folder = Path(tmp) / "bundle"
        shutil.copytree(bundle, folder, symlinks=True)
        index = folder / "index.md"
        if index.is_symlink():
            raise ValueError("index.md must be a regular bundle file")
        original = index.read_bytes().decode("utf-8")
        row = field_row(original, field)
        views = row["views"].split()
        companions = check_bound_text(page, folder, field, views, display_text(row["cell"]))
        edited_cell = EDITED_CELLS[field]
        index.write_bytes((original[:row.start("cell")] + " " + edited_cell + " " + original[row.end("cell"):]).encode("utf-8"))
        before = snapshot(folder)
        command = [sys.executable, str(BUILD), str(index)]
        subprocess.run(command, check=True)
        first = snapshot(folder)
        changed = {p for p in before.keys() | first.keys() if before.get(p) != first.get(p)}
        if changed != {Path(name) for name in views}:
            raise ValueError(f"Expected changes only in the declared {field} views, found {sorted(map(str, changed))}")
        if check_bound_text(page, folder, field, views, display_text(edited_cell)) != companions:
            raise ValueError(f"Editing {field} also changed another bound field")
        print(f"PASS one inventory edit updated Indexer {field.title()} in the deployment and indexing blueprint")
        subprocess.run(command, check=True)
        if snapshot(folder) != first:
            raise ValueError(f"Second build changed bundle files after editing {field}")
        print(f"PASS second build produced a byte-identical bundle after editing {field}")


def verify(bundle):
    bundle = bundle.resolve()
    print(f"Checking {bundle}", flush=True)
    failures = check_inventory(bundle / "index.md")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(java_script_enabled=False)
        page.route(re.compile(r"^https?://"), lambda route: route.abort())
        failures.extend(check_deployment(page, bundle / "deployment.html"))
        for field in EDITED_CELLS:
            try:
                check_rebuild(page, bundle, field)
            except (OSError, ValueError, subprocess.CalledProcessError, BrowserError) as error:
                failures.append(f"svc-indexer.{field} rebuild: {error}")
        browser.close()
    for failure in failures:
        print(f"FAIL {failure}", file=sys.stderr)
    return int(bool(failures))


def check_v1(bundle):
    subprocess.run([sys.executable, str(VALIDATE), str(bundle)], check=True)
    manifest = json.loads((bundle / "bundle.json").read_text(encoding="utf-8"))
    for field, expected in {"kind": "seams", "application_id": "app-document-search",
                            "environment": "production"}.items():
        if manifest[field] != expected:
            raise ValueError(f"bundle.json: expected {field} to be {expected!r}")
    print("PASS native v1 production seam manifest")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    modes.add_parser("run", help="generate with Codex in a new workspace, then verify")
    modes.add_parser("prepare", help="prepare a fresh workspace for a desktop skill run")
    check = modes.add_parser("check", help="verify an existing generated bundle")
    check.add_argument("bundle", type=Path)
    args = parser.parse_args()
    if args.mode == "check":
        return verify(args.bundle)
    workspace = Path(tempfile.mkdtemp(prefix="microservice-seams-indexer-")).resolve()
    shutil.copyfile(HERE / "application.md", workspace / "application.md")
    print(f"Workspace: {workspace}", flush=True)
    if args.mode == "prepare":
        print(PROMPT)
        return 0
    subprocess.run(["codex", "exec", "--ephemeral", "--skip-git-repo-check", "--sandbox", "workspace-write",
                    "-C", str(workspace), PROMPT], cwd=workspace, stdin=subprocess.DEVNULL, check=True)
    bundle = workspace / "bundle"
    check_v1(bundle)
    return verify(bundle)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, subprocess.CalledProcessError, BrowserError) as error:
        sys.exit(f"FAIL {error}")

