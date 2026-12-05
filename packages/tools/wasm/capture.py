"""Turn the reviewed acquisition manifest into attributed OKF capture cards."""
import argparse
from pathlib import Path
import re
from urllib.parse import urlsplit
from layout import PACKAGE
from corpus import REFS, STAMP, annotate, document, utc_now
from sources import EXCERPTS, ROOT, apply_known_metadata, inventory, read_json, tidy, write_json

SUMMARIES = {
    "https://developers.cloudflare.com/workers/runtime-apis/webassembly/":
        "Cloudflare describes where Workers accept compiled Wasm and documents the runtime's SIMD, threading, and WASI boundaries.",
    "https://developers.cloudflare.com/workers/runtime-apis/webassembly/javascript/":
        "A TypeScript Worker imports a compiled module and supplies the imports required by the guest at instantiation.",
    "https://developers.cloudflare.com/workers/runtime-apis/performance/":
        "Cloudflare describes timer behavior for hosted Workers and how local development differs when measuring CPU work.",
    "https://developers.cloudflare.com/workers/languages/rust/":
        "Cloudflare walks through the workers-rs project structure, Rust target, generated build, and Wrangler execution path.",
    "https://go.dev/wiki/WebAssembly":
        "The official wiki relates the standard Go JavaScript target to the matched JavaScript runtime files and browser and Node.js examples.",
    "https://go.dev/doc/go1.24":
        "The Go 1.24 notes establish the introduction of wasmexport, the WASI Preview 1 reactor build mode, and the location of runtime files.",
    "https://tinygo.org/docs/guides/webassembly/wasm/":
        "TinyGo shows how to compile a JavaScript-hosted module and wire it to the TinyGo release's JavaScript runtime helper.",
    "https://github.com/bytecodealliance/wasm-tools":
        "Bytecode Alliance documents tools for printing, validating, and transforming core modules and components.",
    "https://github.com/WebAssembly/binaryen":
        "Binaryen bundles wasm-opt and other tools for manipulating Wasm binaries. Its available transforms depend on the release and enabled features.",
}
TOPICS = {
    "imports": r"\bimports?\b", "exports": r"\bexports?\b",
    "module loading": r"\b(?:load(?:ing|er)|instantiat\w*)\b",
    "linear memory": r"\b(?:memory|buffers?|allocat\w*)\b",
    "bindings": r"\b(?:bindings?|interop|wasm.bindgen)\b",
    "WASI interfaces": r"\bwasi\b", "components": r"\b(?:components?|wit)\b",
    "bundling": r"\b(?:bundl\w*|tree.shaking)\b",
    "binary inspection": r"\b(?:wat|binary format|disassembl\w*)\b",
    "debugging": r"\b(?:debug\w*|troubleshoot\w*|traps?)\b",
    "performance": r"\b(?:benchmark\w*|performance|throughput|profil\w*)\b",
    "optimization": r"\b(?:optimi[sz]\w*|wasm.opt|code size)\b",
    "host capabilities": r"\b(?:sandbox\w*|capabilit\w*|permissions?)\b",
    "threading": r"\b(?:threads?|atomics|sharedarraybuffer)\b",
    "errors": r"\b(?:errors?|failure\w*)\b",
}


def source_title(row):
    title = row.get("title") or row["canonical_url"]
    title = tidy(title)
    if "| Wasm Docs" in title:
        return title.split("| Wasm Docs", 1)[0].strip()
    if urlsplit(row["url"]).hostname == "notes.kodekloud.com":
        return tidy(re.sub(r"\s*[-|]\s*KodeKloud.*", "", title))
    return title[:160]


def summary(row, title):
    canonical = row["canonical_url"]
    if canonical in SUMMARIES:
        return SUMMARIES[canonical]
    if row.get("gap"):
        return f"Consult {title} for evidence about {row['gap'].rstrip('.')}."
    path = urlsplit(row["url"]).path
    topic = row["section"].lower()
    if "just.systems" in canonical:
        return f"Just manual entry for {title}. Use it to locate recipe syntax and runner behavior for the pinned Just release."
    if row["category"] == "skill-maintenance":
        return f"Maintainer reference covering {title}. Use the publisher's current specification or versioned manual to check format and tooling claims."
    if "webassembly-wasm.com" in canonical:
        chapter = path.strip("/").split("/")[0].replace("-", " ")
        return f"Survey entry on {title} from a chapter on {chapter}. Follow up with the applicable host and compiler documentation."
    if "kodekloud.com" in canonical:
        return f"Course reference introducing {title}. Useful for terminology and identifying a demonstration to trace to the upstream tool."
    return f"Source on {title}, collected with {topic}. Review its applicable host and release before using its examples."


def capture(row):
    canonical = row["canonical_url"]
    title = source_title(row)
    card = REFS / "captured" / (row["id"] + ".md")
    existing, old_body, _ = document(card) if card.exists() else ({}, "", 1)
    fields = dict(existing, type="Reference", title=title,
                  description=summary(row, title), resource=canonical, tags=[row["category"]],
                  status="draft", sources=[{"resource": canonical, "id": row["id"]}])
    fields.update({"x-wasm-stage": "captured", "x-wasm-source-id": row["id"],
                   "x-wasm-source-license": row["license"], "x-wasm-retrieved": row["retrieved_at"],
                   "x-wasm-source-revision": row["revision"], "x-wasm-reuse": row["reuse"]})
    if row.get("superseded_by"):
        fields.update(status="deprecated", superseded_by=row["superseded_by"])
        fields["x-wasm-review-state"] = "superseded"
    body = f"\n# {title}\n\n{summary(row, title)}[^" + row["id"] + "]\n"
    headings = " ".join([title, *row.get("headings", [])])
    topics = [label for label, pattern in TOPICS.items() if re.search(pattern, headings, re.I)]
    if topics:
        body += f"\nSubjects covered include {', '.join(topics[:5])}.[^{row['id']}]\n"
        fields["tags"] = [row["category"], *[topic.replace(" ", "-").lower() for topic in topics[:5]]]
    if row["reuse"] == "attributed-excerpt" and canonical in EXCERPTS:
        author, excerpt = EXCERPTS[canonical]
        body += (f"\n> {excerpt}\n\n"
                 f"Excerpt by {author}, released under [{row['license']}]({row['license_evidence']}).[^" + row["id"] + "]\n")
    body += f"\n[^{row['id']}]: [{title}]({canonical})\n"
    if old_body and old_body != body:
        fields["generated"] = {"by": STAMP, "at": utc_now()}
    annotate(card, fields, body)
    return f"- [{title}]({card.name})"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    candidates = read_json(args.candidate)
    expected = {entry["id"] for entry in inventory()}
    if {entry["id"] for entry in candidates} != expected or len(candidates) != len(expected):
        raise SystemExit("The candidate must contain one result per inventory URL")
    cards = REFS / "captured"
    cards.mkdir(exist_ok=True)
    selected = {path.stem for path in cards.glob("src-*.md")}
    for path in REFS.rglob("*.md"):
        if path.parent == cards:
            continue
        fields, _, _ = document(path)
        selected.update(item.get("x-wasm-source-id") for item in (fields.get("sources") or []))
    index = ["# Source captures", ""]
    for row in candidates:
        apply_known_metadata(row)
        if row["id"] in selected and row["outcome"] == "retrieved" and "duplicate_of" not in row:
            index.append(capture(row))
        row.pop("description", None)
        row.pop("headings", None)
    (REFS / "captured/index.md").write_text("\n".join(index) + "\n", encoding="utf-8")
    write_json(PACKAGE / "maintainers/sources.json", candidates)


if __name__ == "__main__":
    main()
