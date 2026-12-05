"""Inventory, fetch, and compare the corpus's public sources."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from urllib.parse import urljoin, urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "maintainers/sources.json"
CONTEXT = ROOT / "maintainers/context.md"
DISCOVERED = ROOT / "maintainers/discovered.json"
CLOUD_LICENSE = "https://github.com/cloudflare/cloudflare-docs/blob/production/LICENSE"
GO_LICENSE = "https://go.dev/copyright"
EXCERPTS = {
    "https://developers.cloudflare.com/workers/runtime-apis/webassembly/": (
        "Cloudflare", "SIMD is supported on Workers."),
    "https://go.dev/doc/go1.24": (
        "The Go Authors", "The support files for WebAssembly have been moved to lib/wasm from misc/wasm."),
}


def tidy(value):
    return " ".join(value.split())


class Page(HTMLParser):
    """Extract identity and reuse signals without executing page content."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.description = ""
        self.canonical = ""
        self.license_url = ""
        self.modified = ""
        self.headings = []
        self.text_target = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        relation = (attrs.get("rel") or "").lower().split()
        if tag == "title" and not self.title:
            self.text_target = tag
        if tag in {"h1", "h2", "h3"}:
            self.text_target = tag
            self.headings.append("")
        if tag in {"link", "a"} and "license" in relation:
            self.license_url = attrs.get("href") or ""
        if tag == "link" and "canonical" in relation:
            self.canonical = attrs.get("href") or ""
        if tag == "meta":
            name = (attrs.get("name") or attrs.get("property") or "").lower()
            content = attrs.get("content") or ""
            if name in {"description", "og:description"} and not self.description:
                self.description = content
            if name in {"article:modified_time", "og:updated_time"}:
                self.modified = content

    def handle_endtag(self, tag):
        if tag == self.text_target:
            self.text_target = None

    def handle_data(self, data):
        if self.text_target == "title":
            self.title += data
        elif self.text_target in {"h1", "h2", "h3"}:
            self.headings[-1] += data


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")


def identity(url):
    return "src-" + sha256(url.encode()).hexdigest()[:16]


def normalized_url(url):
    parts = urlsplit(url)
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path or "/", parts.query, ""))


def source_category(url, section):
    host = urlsplit(url).hostname
    if section in {"Skill format and writing", "AGENTS.md format and writing",
                   "OKF, OpenLore, and QMD", "Just and maintenance recipes"}:
        return "skill-maintenance"
    if host in {"developers.cloudflare.com", "wasmer.io", "spin.fermyon.dev", "wasmcloud.com"}:
        return "platform-or-tool"
    tools = {"WebAssembly/wabt", "WebAssembly/tool-conventions", "WAVM/WAVM", "wasm3/wasm3",
             "alexcrichton/wasm-gc", "bytecodealliance/lucet", "nebulet/nebulet", "rianhunter/wasmjit"}
    if host == "github.com" and urlsplit(url).path.strip("/") in tools:
        return "platform-or-tool"
    return "wasm-content"


def inventory():
    appendix = CONTEXT.read_text(encoding="utf-8").split("## Appendix.", 1)[1]
    results = {}
    section = ""
    for line in appendix.splitlines():
        if line.startswith("### "):
            section = line.removeprefix("### ")
        match = re.fullmatch(r"- <(https://[^>]+)>", line)
        if match:
            url = match[1]
            results.setdefault(url, {"id": identity(url), "url": url, "origin": "seed",
                                     "section": section, "category": source_category(url, section)})
    if len(results) != 186:
        raise ValueError(f"expected 186 distinct seeds, found {len(results)}")
    for entry in read_json(DISCOVERED):
        url = entry["url"]
        results.setdefault(url, {"id": identity(url), "origin": "discovery", **entry})
    return list(results.values())


def response_headers(path):
    headers = {}
    if path.is_file():
        for line in path.read_text(encoding="iso-8859-1").splitlines():
            if line.startswith("HTTP/"):
                headers = {}
            elif ":" in line:
                name, value = line.split(":", 1)
                headers[name.lower()] = value.strip()
    return headers


def fetch_source(seed, cache):
    result = dict(seed, retrieved_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  canonical_url=normalized_url(seed["url"]), reuse="summary-only",
                  license=None, license_evidence=None, revision=None, body_sha256=None)
    with TemporaryDirectory() as directory:
        body = Path(directory) / "body"
        headers = Path(directory) / "headers"
        command = ["curl", "--silent", "--show-error", "--location", "--max-redirs", "7",
                   "--proto", "=https", "--proto-redir", "=https", "--compressed",
                   "--connect-timeout", "8", "--max-time", "24", "--max-filesize", "3000000",
                   "--user-agent", "WASM-Engineering-Reference-Refresh/1.0",
                   "--dump-header", str(headers), "--output", str(body),
                   "--write-out", "%{response_code}\n%{url_effective}\n%{content_type}",
                   seed["url"]]
        response = subprocess.run(command, text=True, capture_output=True, check=False)
        status, final_url, content_type = (response.stdout.splitlines() + ["", "", ""])[:3]
        status = int(status) if status.isdigit() and status != "000" else None
        final_url = final_url or seed["url"]
        result.update(http_status=status, final_url=final_url, content_type=content_type,
                      canonical_url=normalized_url(final_url),
                      redirected=normalized_url(final_url) != normalized_url(seed["url"]))
        if response.returncode or status is None or not 200 <= status < 300 or not body.is_file():
            result.update(outcome="inaccessible", detail=response.stderr.strip() or f"HTTP {status}")
            return result
        data = body.read_bytes()
        meta = response_headers(headers)
        page = Page()
        if "html" in content_type:
            page.feed(data.decode("utf-8", errors="replace"))
        if page.canonical:
            canonical = urljoin(final_url, page.canonical)
            if urlsplit(canonical).scheme == "https":
                result["canonical_url"] = normalized_url(canonical)
        version = re.search(r"/(?:tag|blob|tree|releases)/([a-f0-9]{12,}|v?[0-9][^/#?]*)", final_url)
        result.update(outcome="retrieved", body_sha256=sha256(data).hexdigest(),
                      title=tidy(page.title) or None, description=tidy(page.description)[:500] or None,
                      headings=[tidy(heading) for heading in page.headings if tidy(heading)][:12],
                      revision=(version[1] if version else None) or page.modified or meta.get("last-modified"),
                      etag=meta.get("etag"),
                      license_evidence=urljoin(final_url, page.license_url) if page.license_url else None)
        spdx = re.search(r"creativecommons\.org/licenses/(by(?:-nc)?(?:-sa)?)/(\d\.\d)", page.license_url)
        if spdx:
            result.update(license=f"CC-{spdx[1].upper()}-{spdx[2]}", reuse="attributed-excerpt")
        if b"This repository was archived by the owner" in data or b'"isArchived":true' in data:
            result["archived"] = True
        if urlsplit(final_url).hostname == "github.com":
            license_match = re.search(rb'"license":\{"spdxId":"([^"]+)"', data)
            if license_match and license_match[1] != b"NOASSERTION":
                result.update(license=license_match[1].decode(), license_evidence=final_url)
        if cache:
            (cache / result["id"]).write_bytes(data)
        return result


def summarize_changes(before, after):
    old = {row["id"]: row for row in before}
    new = {row["id"]: row for row in after}
    fields = ("canonical_url", "outcome", "http_status", "revision", "body_sha256", "license",
              "reuse", "duplicate_of", "superseded_by", "archived")
    changed = []
    for key in sorted(old.keys() & new.keys()):
        delta = {field: {"from": old[key].get(field), "to": new[key].get(field)}
                 for field in fields if old[key].get(field) != new[key].get(field)}
        if delta:
            changed.append({"id": key, "url": new[key]["url"], "changes": delta})
    return {"added": sorted(new.keys() - old.keys()), "removed": sorted(old.keys() - new.keys()),
            "changed": changed, "unchanged": len(old.keys() & new.keys()) - len(changed)}


def apply_known_metadata(row):
    host = urlsplit(row["canonical_url"]).hostname
    if host == "developers.cloudflare.com":
        row.update(license="CC-BY-4.0", license_evidence=CLOUD_LICENSE)
    if host == "go.dev":
        row.update(license="CC-BY-4.0", license_evidence=GO_LICENSE)
    if row["outcome"] == "retrieved" and row["canonical_url"] in EXCERPTS:
        row["reuse"] = "attributed-excerpt"
    if row.get("archived") and row["url"] == "https://github.com/bytecodealliance/lucet":
        row["superseded_by"] = "https://github.com/bytecodealliance/wasmtime"


def refresh(output, cache, workers):
    if Path(output).resolve() == BASELINE:
        raise ValueError("refresh output must be separate from the reviewed baseline")
    if cache:
        cache.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        records = list(pool.map(lambda seed: fetch_source(seed, cache), inventory()))
    seen = {}
    for row in records:
        apply_known_metadata(row)
        if row["outcome"] == "retrieved":
            canonical = row["canonical_url"]
            if canonical in seen:
                row["duplicate_of"] = seen[canonical]
            else:
                seen[canonical] = row["id"]
    write_json(output, records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    inventory_parser = commands.add_parser("inventory")
    inventory_parser.add_argument("output", type=Path)
    refresh_parser = commands.add_parser("refresh")
    refresh_parser.add_argument("output", type=Path)
    refresh_parser.add_argument("--raw-cache", type=Path)
    refresh_parser.add_argument("--workers", type=int, choices=range(1, 17), default=8)
    review_parser = commands.add_parser("review")
    review_parser.add_argument("candidate", type=Path)
    review_parser.add_argument("output", type=Path)
    review_parser.add_argument("--baseline", type=Path, default=BASELINE)
    args = parser.parse_args()
    if args.command == "inventory":
        write_json(args.output, inventory())
    elif args.command == "refresh":
        refresh(args.output, args.raw_cache, args.workers)
    else:
        write_json(args.output, summarize_changes(read_json(args.baseline), read_json(args.candidate)))


if __name__ == "__main__":
    main()
