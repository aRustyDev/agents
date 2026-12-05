"""Validate, index, and audit the single Markdown corpus."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unicodedata
from urllib.parse import unquote, urlsplit
from uuid import UUID, uuid4
from markdown_it import MarkdownIt
import yaml
from layout import CHECKOUT, PACKAGE
from sources import ROOT, read_json, write_json

REFS = ROOT / "docs/refs"
REPORTS = ROOT / "docs/reports"
LORE = CHECKOUT.parent / "OKF"
PARSER = MarkdownIt("commonmark").enable("table")
STAGES = {"captured", "refined", "distilled"}
FOOTNOTE_DEF = re.compile(r"^\[\^[^\]\n]+\]:.*(?:\n(?: {4}|\t)[^\n]*)*", re.M)
FOOTNOTE_REF = re.compile(r"\[\^([^\]\n]+)\]")
FOOTNOTE_LABEL = re.compile(r"^\[\^([^\]\n]+)\]:\s*", re.M)
WORD = re.compile(r"[^\W_]+(?:['’\-][^\W_]+)*", re.UNICODE)
STAMP = "codex/wasm-corpus"


def document(path):
    raw = path.read_text(encoding="utf-8")
    match = re.match(r"\A---\n(.*?)\n---\n", raw, re.S)
    if not match:
        if raw.startswith("---\n"):
            raise ValueError(f"{path}: unterminated frontmatter")
        return {}, raw, 1
    fields = yaml.safe_load(match[1])
    if not isinstance(fields, dict):
        raise ValueError(f"{path}: expected a frontmatter mapping")
    return fields, raw[match.end():], raw[:match.end()].count("\n") + 1


def save(path, fields, body):
    header = yaml.safe_dump(fields, sort_keys=False, allow_unicode=True, width=110)
    raw = "---\n" + header + "---\n" + body
    if not path.exists() or path.read_text(encoding="utf-8") != raw:
        path.write_text(raw, encoding="utf-8")


def markdown(body):
    body = FOOTNOTE_REF.sub("", FOOTNOTE_DEF.sub("", body))
    inline = [child for token in PARSER.parse(body) if token.type == "inline"
              for child in token.children or []]
    text = " ".join(token.content for token in inline if token.type == "text")
    text = re.sub(r"https?://[^\s)<>]+", "", text)
    text = unicodedata.normalize("NFKC", text).casefold()
    return [word for word in WORD.findall(text) if any(ch.isalpha() for ch in word)]


def links(body):
    for token in PARSER.parse(FOOTNOTE_DEF.sub("", body)):
        for child in token.children or []:
            if child.type in {"link_open", "image"}:
                yield child.attrGet("href" if child.type == "link_open" else "src")


def outbound_urls(body):
    return list(dict.fromkeys(link for link in links(FOOTNOTE_LABEL.sub("", body))
                              if urlsplit(link).scheme in {"http", "https"}))


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def annotate(path, fields, body):
    if "x-wasm-id" not in fields:
        fields["x-wasm-id"] = str(uuid4())
    fields.setdefault("id", fields["x-wasm-id"])
    fields.setdefault("generated", {"by": STAMP, "at": utc_now()})
    fields.setdefault("x-wasm-review-state", "wip")
    fields.setdefault("x-wasm-needs", ["review", "verification"])
    fields["x-wasm-word-count"] = len(markdown(body))
    fields["x-wasm-outbound-links"] = outbound_urls(body)
    save(path, fields, body)


def files(root=REFS):
    return sorted(path for path in root.rglob("*.md") if not any(
        part.startswith(".") for part in path.relative_to(root).parts))


def timestamp_valid(value):
    try:
        return datetime.fromisoformat(value).utcoffset() is not None
    except (TypeError, ValueError):
        return False


def local_target(path, link, root):
    parsed = urlsplit(link)
    if parsed.scheme or parsed.netloc or not parsed.path:
        return None
    relative = unquote(parsed.path)
    if relative.startswith("/"):
        return root / relative.lstrip("/")
    return path.parent / relative


def validate(root=REFS):
    errors, unresolved, identifiers = [], [], {}
    for path in files(root):
        rel = path.relative_to(root)
        try:
            fields, body, _ = document(path)
        except (ValueError, yaml.YAMLError) as exc:
            errors.append({"path": str(rel), "error": str(exc)})
            continue
        for link in links(body):
            target = local_target(path, link, root)
            if target is not None and not target.exists():
                unresolved.append({"path": str(rel), "link": link})
        if not fields.get("type") or path.name == "SUMMARY.md":
            continue
        issues = []
        for name in ("title", "description", "tags", "x-wasm-id", "sources", "generated"):
            if not fields.get(name):
                issues.append(f"missing {name}")
        identifier = str(fields.get("x-wasm-id"))
        try:
            if UUID(identifier).version != 4 or fields.get("id") != identifier:
                issues.append("expected matching UUIDv4 id and x-wasm-id")
        except ValueError:
            issues.append("invalid UUID")
        if identifier in identifiers:
            issues.append(f"duplicate UUID also used by {identifiers[identifier]}")
        identifiers[identifier] = str(rel)
        if fields.get("x-wasm-stage") not in STAGES:
            issues.append("invalid corpus stage")
        if fields.get("status") not in {"draft", "stable", "deprecated"}:
            issues.append("invalid status")
        verified = fields.get("verified", [])
        if not isinstance(verified, list):
            verified = [None]
        events = [fields.get("generated"), *verified]
        if any(not isinstance(event, dict) or not event.get("by") or not timestamp_valid(event.get("at"))
               for event in events):
            issues.append("expected actor and RFC 3339 timestamp with offset")
        if fields.get("x-wasm-word-count") != len(markdown(body)):
            issues.append("stale normalized prose count")
        if fields.get("x-wasm-outbound-links") != outbound_urls(body):
            issues.append("stale outbound URL inventory")
        sources = fields.get("sources", [])
        if not isinstance(sources, list) or not all(isinstance(source, dict) for source in sources):
            sources = []
        ids = [source.get("id") for source in sources]
        valid_ids = {identifier for identifier in ids if isinstance(identifier, str) and identifier}
        if not sources or not all(isinstance(source.get("resource"), str) and source["resource"]
                                  for source in sources) or len(valid_ids) != len(ids):
            issues.append("invalid or duplicate source IDs")
        refs = set(FOOTNOTE_REF.findall(FOOTNOTE_DEF.sub("", body)))
        if not refs or refs - valid_ids or refs - set(FOOTNOTE_LABEL.findall(body)):
            issues.append("missing or unresolved source footnotes")
        errors.extend({"path": str(rel), "error": issue} for issue in issues)
    return {"errors": errors, "unresolved": unresolved, "typed_documents": len(identifiers)}


def stats(root=REFS):
    vocabulary = Counter()
    counts = {}
    for path in files(root):
        fields, body, _ = document(path)
        if fields.get("type") and path.name != "SUMMARY.md":
            words = markdown(body)
            counts[path.relative_to(root).as_posix()] = len(words)
            vocabulary.update(words)
    return {"total": sum(counts.values()), "word_counts": counts,
            "vocabulary": dict(sorted(vocabulary.items()))}


def lore_run(config, root, *args, expect=(0,)):
    lore = Path(os.environ.get("LORE_OKF_ROOT", LORE)).resolve()
    python = os.environ.get("LORE_OKF_PYTHON")
    runner = [python] if python else ["uv", "run", "--locked", "python"]
    result = subprocess.run([*runner, "-m", "lore_okf", "--config", str(config),
                             "--source-root", str(root), *args],
                            cwd=lore, text=True, capture_output=True, check=False)
    if result.returncode not in expect:
        raise RuntimeError(f"lore_okf {args[0]}: {result.stderr.strip() or result.stdout.strip()}")
    return json.loads(result.stdout)


def fingerprint():
    lore = Path(os.environ.get("LORE_OKF_ROOT", LORE)).resolve()
    paths = {*lore.glob("lore_okf/*.py"), *lore.glob("tests/wasm/**/*.md"),
             lore / "tests/wasm/lore.json", lore / "pyproject.toml", lore / "uv.lock"}
    python = os.environ.get("LORE_OKF_PYTHON")
    runner = [python] if python else ["uv", "run", "--locked", "python"]
    version = subprocess.check_output([*runner, "--version"], cwd=lore, text=True).strip()
    return {"python": version,
            "files": {path.relative_to(lore).as_posix(): sha256(path.read_bytes()).hexdigest()
                      for path in sorted(paths)}}


def graph(root=ROOT, output=REPORTS, prefix="", back_target=None):
    config = root / "lore.json" if (root / "lore.json").is_file() else PACKAGE / "lore.json"
    bundle = "/docs/refs"
    actual_fingerprint = fingerprint()
    locked = PACKAGE / "maintainers/lore-okf-lock.json"
    if locked.exists() and actual_fingerprint != read_json(locked):
        raise RuntimeError("lore_okf checkout or Python does not match maintainers/lore-okf-lock.json")
    for command in ("graph", "stats", "orphans"):
        result = lore_run(config, root, command, "--bundle", bundle)
        write_json(output / f"{prefix}{command}.json", result)
    if back_target:
        result = lore_run(config, root, "backlinks", "--bundle", bundle, back_target)
        write_json(output / f"{prefix}backlinks.json", result)
    write_json(output / "lore-okf-fingerprint.json", actual_fingerprint)


def body_backlinks(root=ROOT):
    """Use the occurrence engine shared by the lore_okf backlinks command."""
    lore = Path(os.environ.get("LORE_OKF_ROOT", LORE)).resolve()
    python = os.environ.get("LORE_OKF_PYTHON")
    runner = [python] if python else ["uv", "run", "--locked", "python"]
    program = """import json, sys
from lore_okf.config import load_config
from lore_okf.navigation import inspect_bundle
config = load_config(sys.argv[1], sys.argv[2])
_, _, references, _, _ = inspect_bundle(config, config.resolve('/docs/refs'))
print(json.dumps([r for r in references if r['kind'] == 'body']))
"""
    output = subprocess.check_output([*runner, "-c", program, str(PACKAGE / "lore.json"), str(root)],
                                     cwd=lore, text=True)
    return json.loads(output)


def update_backlinks():
    grouped = defaultdict(list)
    starts = {path.relative_to(REFS).as_posix(): document(path)[2] for path in files()}
    for row in body_backlinks():
        uuid = row["location"].split(":")[0] if row["location"] else None
        grouped[row["target"]].append({"source": row["source"], "id": uuid,
                                       "line": row["line"] - starts[row["source"]] + 1})
    for path in files():
        fields, body, _ = document(path)
        if fields.get("type") and path.name != "SUMMARY.md":
            fields["x-wasm-backlinks"] = grouped[path.relative_to(REFS).as_posix()]
            save(path, fields, body)


def audit():
    with tempfile.TemporaryDirectory(prefix="wasm-skill-audit-") as temp:
        stage = Path(temp)
        config = stage / "lore.json"
        write_json(config, {"docsets": {"distilled": {"paths": ["/"]}}})
        shutil.copyfile(ROOT / "SKILL.md", stage / "SKILL.md")
        for path in files():
            fields, _, _ = document(path)
            if fields.get("x-wasm-stage") == "distilled" or path.name == "index.md":
                dest = stage / path.relative_to(ROOT)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, dest)
        result = lore_run(config, stage, "audit", "--bundle", "/", expect=(0, 1))
    counts = {path: document(ROOT / path)[0]["x-wasm-word-count"] for path in result.get("distances", {})}
    total = sum(counts.values())
    direct = sum(counts[path] for path, distance in result.get("distances", {}).items() if distance == 1)
    coverage = direct / total if total else 0
    required = {
        urlsplit(href).path for href in links((ROOT / "SKILL.md").read_text())
        if urlsplit(href).path.startswith("docs/refs/") and Path(urlsplit(href).path).name != "index.md"
    }
    unreachable = [path for path in counts if result["distances"][path] is None]
    missing = sorted(path for path in required
                     if not (ROOT / path).is_file()
                     or (document(ROOT / path)[0].get("x-wasm-stage") == "distilled"
                         and result["distances"].get(path) != 1))
    result.update(normalized_words=total, one_hop_words=direct, one_hop_word_coverage=coverage,
                  unreachable=unreachable, missing_direct_guides=missing)
    result["passed"] = not missing and not unreachable
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["metadata", "backlinks", "validate", "vocabulary",
                                            "graph", "pilot", "audit", "check"])
    parser.add_argument("--output", type=Path, default=REPORTS)
    args = parser.parse_args()
    cmd = args.command
    if cmd == "metadata":
        for path in files():
            fields, body, _ = document(path)
            if fields.get("type") and path.name != "SUMMARY.md":
                annotate(path, fields, body)
    if cmd == "backlinks":
        update_backlinks()
        write_json(args.output / "body-backlinks.json", body_backlinks())
    if cmd in {"validate", "check"}:
        result = validate()
        write_json(args.output / "contract.json", result)
        if result["errors"] or result["unresolved"]:
            print(json.dumps(result, indent=2))
            return 1
    if cmd in {"vocabulary", "check"}:
        write_json(args.output / "vocabulary.json", stats())
    if cmd in {"graph", "check"}:
        graph(output=args.output)
    if cmd == "pilot":
        fixture = Path(os.environ.get("LORE_OKF_ROOT", LORE)).resolve() / "tests/wasm"
        command = lore_run(fixture / "lore.json", fixture, "audit", "--bundle", "/wasm")
        write_json(args.output / "upstream-wasm-audit.json", command)
        graph(PACKAGE / "tests/pilot", args.output, "pilot-", "wasm/binary.md")
    if cmd in {"audit", "check"}:
        result = audit()
        write_json(args.output / "audit.json", result)
        if not result["passed"]:
            print(json.dumps(result, indent=2))
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
