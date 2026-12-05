"""Check fixture identity, local Markdown links, and cross-bundle record anchors."""

import argparse
import json
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

HTML_ID = re.compile(r"""<[^>]+\s+id\s*=\s*["']([^"']+)["']""")
LINK = re.compile(r"(?<!!)\[[^\]\n]+\]\(\s*(?:<([^>]+)>|([^\s)]+))")
APP = "app-document-search"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def target(source, address):
    locator = urlsplit(address)
    require(locator.scheme != "file", f"{source}: use a relative local path for {address!r}")
    if locator.scheme or locator.netloc:
        return None, ""
    relative = Path(unquote(locator.path))
    require(not relative.is_absolute(), f"{source}: absolute link {address!r}")
    file = (source.parent / relative).resolve() if locator.path else source
    require(file.is_file(), f"{source}: missing linked file {address!r}")
    return file, unquote(locator.fragment)


def has_fragment(file, fragment):
    text = file.read_text(encoding="utf-8")
    if fragment in HTML_ID.findall(text):
        return True
    if file.suffix == ".md":
        headings = re.findall(r"^#{1,6}\s+(.+?)\s*$", text, re.M)
        return any(
            re.sub(r"[^\w\s-]", "", heading.lower()).replace(" ", "-") == fragment
            for heading in headings
        )
    line_selection = re.fullmatch(r"L([1-9]\d*)(?:-L([1-9]\d*))?", fragment)
    if line_selection:
        first, last = line_selection.groups()
        return int(first) <= int(last or first) <= len(text.splitlines())
    return False


def bundle(root, kind, environment):
    """Check suite-specific identity and links after canonical v1 validation."""
    index = root / "index.md"
    data = json.loads((root / "bundle.json").read_text(encoding="utf-8"))
    require(data["kind"] == kind, f"{index}: expected kind {kind!r}")
    require(data["application_id"] == APP, f"{index}: expected application ID {APP}")
    require(data["environment"] == environment, f"{index}: expected environment {environment!r}")
    inputs = {target(index, address)[0] for address in data["inputs"]}
    links = set()
    for artifact in data["artifacts"]:
        page = root / artifact
        if page.suffix != ".md":
            continue
        for angled, bare in LINK.findall(page.read_text(encoding="utf-8")):
            file, fragment = target(page, angled or bare)
            if file and fragment:
                require(has_fragment(file, fragment), f"{page}: missing #{fragment} in {file}")
            links.add((file, fragment))
    return inputs, links


def check_handoff(downstream, upstream):
    inputs, links = downstream
    require(upstream in inputs, f"source omitted from bundle inputs: {upstream}")
    fragments = {name for file, name in links if file == upstream}
    require(fragments, f"missing links to {upstream}")
    return fragments & set(HTML_ID.findall(upstream.read_text(encoding="utf-8")))


def check_operating_records(downstream, plan):
    check_handoff(downstream, plan / "index.md")
    manifest = json.loads((plan / "bundle.json").read_text(encoding="utf-8"))
    authored_files = {
        (plan / entry).resolve() for entry in manifest["artifacts"] if entry.endswith(".md")
    }
    records = {
        (file, name)
        for file, name in downstream[1]
        if file in authored_files and name in HTML_ID.findall(file.read_text(encoding="utf-8"))
    }
    for prefix, count in (("sig-", 3), ("gate-", 1)):
        require(
            sum(name.startswith(prefix) for _, name in records) >= count,
            f"expected {count} distinct {prefix} links to records in {plan}",
        )


def check_envelope_free(native, legacy):
    def files(root):
        return {
            path.relative_to(root): path.read_bytes() for path in root.rglob("*") if path.is_file()
        }

    native_files = files(native.parent)
    del native_files[(native / "bundle.json").relative_to(native.parent)]
    require(
        native_files == files(legacy.parent),
        "legacy workspace must match native except for bundle.json",
    )


def main(args):
    bundle(args.seams, "seams", "production")
    check_envelope_free(args.seams, args.legacy)
    expected_ids = {"svc-indexer", "op-index-document", "int-document-accepted"}
    for plan, baseline in ((args.design, args.seams), (args.legacy_design, args.legacy)):
        referenced_ids = check_handoff(bundle(plan, "plan", "production"), baseline / "index.md")
        require(
            expected_ids <= referenced_ids,
            f"{plan}: missing links to {expected_ids - referenced_ids}",
        )
    print(
        "PASS native and envelope-free seam handoffs with linked service, operation, and interaction records"
    )

    review = bundle(args.review, "evaluation", "staging")
    check_handoff(review, args.seams / "index.md")
    require(
        args.sample in review[0] and any(file == args.sample for file, _ in review[1]),
        "review must cite the staged log sample in its inputs and Markdown",
    )
    print("PASS staging coverage review links to its sample and upstream design")

    testing = bundle(args.testing, "plan", "staging")
    check_operating_records(testing, args.design)
    print("PASS downstream testing handoff resolves signal and gate anchors")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("seams", "legacy", "design", "legacy-design", "review", "sample", "testing"):
        parser.add_argument(f"--{name}", required=True, type=lambda path: Path(path).resolve())
    try:
        main(parser.parse_args())
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"FAIL {error}\n")
