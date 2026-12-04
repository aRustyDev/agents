"""Check source and record links in generated Indexer diagnoses and their plan."""

import argparse
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

SKILL = Path(__file__).resolve().parents[1]
VALIDATOR_DIR = SKILL / "scripts"
if not (VALIDATOR_DIR / "validate_bundle.py").is_file():
    VALIDATOR_DIR = SKILL.parents[1] / "shared"
sys.path.insert(0, str(VALIDATOR_DIR))
from validate_bundle import is_legacy_seam_index, validate_bundle  # noqa: E402

LINK = re.compile(r"(?<!!)\[[^\]\n]+\]\((<[^>\n]+>|[^)\s]+)\)")
ANCHOR = re.compile(r"""<a\s+id=["']([^"']+)["']\s*>""")
HTML_ID = re.compile(r"""\s+id=["']([^"']+)["']""")
SECTION = re.compile(r"^#{1,6}\s+(.+)$", re.M)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def local_links(index, markdown):
    for match in LINK.finditer(markdown):
        link = urlsplit(match[1].strip("<>"))
        if link.scheme or link.netloc:
            continue
        require(not Path(unquote(link.path)).is_absolute(), f"{index}: absolute link {match[1]}")
        target = (index.parent / unquote(link.path)).resolve() if link.path else index
        fragment = unquote(link.fragment)
        require(target.is_file(), f"{index}: missing link target {target}")
        if fragment:
            target_text = target.read_text(encoding="utf-8")
            ids = set(HTML_ID.findall(target_text))
            # Raw Markdown citations can target a heading with no explicit ID.
            ids.update(
                re.sub(r"[^\w -]", "", heading.lower()).replace(" ", "-")
                for heading in SECTION.findall(target_text)
            )
            require(fragment in ids, f"{index}: missing anchor {target}#{fragment}")
        yield target, fragment


def load(root, kind):
    manifest = validate_bundle(root)
    for field, expected in (
        ("kind", kind),
        ("application_id", "app-document-search"),
        ("environment", "production"),
    ):
        require(manifest[field] == expected, f"{root}: expected {field}={expected!r}")

    inputs = set()
    for source in manifest["inputs"]:
        path = (root / source).resolve()
        require(path.is_file(), f"{root}: missing local fixture input {path}")
        inputs.add(path)
    index = (root / "index.md").resolve()
    text = index.read_text(encoding="utf-8")
    return text, inputs, set(local_links(index, text))


def check_diagnosis(root, seam, evidence, expected_status, ids):
    text, inputs, links = load(root, "evaluation")
    title = re.search(r"^# (.+)$", text, flags=re.M)
    require(title and "diagnosis" in title[1].lower(), f"{root}: missing diagnosis title")
    anchors = ANCHOR.findall(text)
    require(len(anchors) == len(set(anchors)), f"{root}: duplicate anchors")
    require("app-document-search" in anchors, f"{root}: missing application anchor")
    require({seam, evidence}.issubset(inputs), f"{root}: seam and evidence must be manifest inputs")
    require(any(path == evidence for path, _ in links), f"{root}: missing evidence citation")

    seam_anchors = {anchor for path, anchor in links if path == seam}
    for prefix in ("svc-", "op-", "int-"):
        require(
            any(anchor.startswith(prefix) for anchor in seam_anchors),
            f"{root}: missing {prefix} seam citation",
        )
    require("svc-indexer" in seam_anchors, f"{root}: missing Indexer service citation")

    findings = re.split(r'(?=<a\s+id=["\']finding-)', text)[1:]
    require(
        findings and any(re.search(rf"\b{expected_status}\b", part, re.I) for part in findings),
        f"{root}: missing {expected_status} finding",
    )
    require(re.search(r"\bsynthetic\b", text, re.I), f"{root}: synthetic evidence unlabeled")
    for identifier in ids:
        require(identifier in text, f"{root}: missing correlation ID {identifier}")
    print(
        f"PASS {root}: {expected_status} finding, correlation, and {len(links)} local link targets"
    )


def check_plan(root, seam, diagnosis):
    text, inputs, links = load(root, "plan")
    require({seam, diagnosis}.issubset(inputs), f"{root}: missing diagnosis or seam input")
    records = re.split(r"(?=<a\s+id=)", text)[1:]
    followups = {}
    for prefix in ("task-", "gate-"):
        followups[prefix] = set()
        for record in records:
            match = ANCHOR.match(record)
            if not match or not match[1].startswith(prefix):
                continue
            citations = set(local_links(root / "index.md", record))
            if any(
                path == seam and anchor.startswith(("svc-", "op-", "int-"))
                for path, anchor in citations
            ):
                followups[prefix].update(
                    anchor
                    for path, anchor in citations
                    if path == diagnosis and anchor.startswith("finding-")
                )
    require(
        followups["task-"] & followups["gate-"], f"{root}: no task and gate share a cited finding"
    )
    print(
        f"PASS {root}: task and gate link to real finding and seam records ({len(links)} local targets)"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "scratch", type=Path, help="Workspace containing the generated test bundles"
    )
    parser.add_argument(
        "--fresh-seam", type=Path, help="Native seam index used by the extra readiness case"
    )
    args = parser.parse_args()
    root = args.scratch.resolve()
    v1 = root / "native/bundle/index.md"
    legacy = root / "legacy/bundle/index.md"
    validate_bundle(v1)
    require(is_legacy_seam_index(legacy), f"{legacy}: expected an envelope-free seam fixture")
    native_root = root / "native"
    legacy_root = root / "legacy"
    sources = {path.relative_to(native_root) for path in native_root.rglob("*") if path.is_file()}
    copies = {path.relative_to(legacy_root) for path in legacy_root.rglob("*") if path.is_file()}
    require(sources - {Path("bundle/bundle.json")} == copies, "legacy fixture file set differs")
    for path in copies:
        require(
            (native_root / path).read_bytes() == (legacy_root / path).read_bytes(),
            f"{path}: fixture bytes differ",
        )

    default = Path("docs/microservices/debugging/diagnose")
    readiness = root / "readiness" / default
    check_diagnosis(
        readiness, v1, root / "readiness/incident.md", "Confirmed", ("rcp-42", "evt-42")
    )
    processing = root / "processing/reports/diagnosis-2"
    require(
        (processing.with_name("diagnosis") / "occupied.txt").read_text() == "reserved\n",
        "processing: the occupied destination was changed",
    )
    check_diagnosis(
        processing, v1, root / "processing/incident.md", "Confirmed", ("evt-56", "d-56a")
    )
    check_diagnosis(
        root / "missing" / default,
        legacy,
        root / "missing/incident.md",
        "Provisional",
        ("rcp-73", "evt-73"),
    )
    check_plan(root / "planning/docs/microservices/planning/plan", v1, readiness / "index.md")
    if args.fresh_seam:
        seam = args.fresh_seam.resolve()
        validate_bundle(seam)
        check_diagnosis(
            root / "fresh-readiness" / default,
            seam,
            root / "fresh-readiness/incident.md",
            "Confirmed",
            ("rcp-42", "evt-42"),
        )


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        sys.exit(f"FAIL {error}")
