#!/usr/bin/env python3
"""Check staged navigation and resolve the exact lookup records a build consumes."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

import yaml

QA = Path(__file__).resolve().parent
WORKSPACE = QA.parents[2]
LINKS = re.compile(r'\[[^\]\n]+\]\(([^\s)]+)\)')
PINNED_CORPUS = re.compile(
    r'https://github\.com/aRustyDev/agents/tree/[0-9a-f]{40}/content/skills/wasm-engineering'
)


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def files(root):
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob('*'))
        if path.is_file()
    }


def check_navigation(skill, canonical, examples):
    entry = skill / 'SKILL.md'
    for link in LINKS.findall(entry.read_text()):
        if PINNED_CORPUS.fullmatch(link):
            continue
        url = urlsplit(link)
        require(not url.scheme and not url.netloc, f'Unexpected external navigation {link}')
        if url.path.startswith('docs/refs/'):
            expected = canonical / url.path.removeprefix('docs/refs/')
        elif url.path.startswith('examples/'):
            expected = examples / url.path.removeprefix('examples/')
        else:
            raise ValueError(f'Unexpected navigation group for {link}')
        target = skill / url.path
        require(target.is_file() and expected.is_file(), f'{entry}: missing {link}')
        if target.resolve() != expected.resolve():
            require(target.read_bytes() == expected.read_bytes(), f'{link}: content differs')
        if url.fragment:
            headings = re.findall(r'^#{1,6} (.+)$', target.read_text(), flags=re.MULTILINE)
            slugs = {re.sub(r'[^\w\s-]', '', heading.lower()).replace(' ', '-') for heading in headings}
            require(url.fragment in slugs, f'{link}: missing section')
        print(f'PASS navigation {link} -> {target.resolve()}')


def check_citations(root, receipt):
    root_metadata = yaml.safe_load((root / 'index.md').read_text().split('---', 2)[1])
    require(root_metadata['okf_version'] == '0.3', 'Unexpected OKF root version')
    for lookup in receipt['lookups']:
        doc = root / lookup['document']
        _, metadata, body = doc.read_text().split('---', 2)
        fields = yaml.safe_load(metadata)
        identifier = lookup['document_uuid']
        require(fields['id'] == fields['x-wasm-id'] == identifier, f'{doc}: wrong document UUID')
        expected = lookup['source_id']
        matches = [source for source in fields['sources'] if source['id'] == expected]
        require(len(matches) == 1, f'{doc}: source {expected} missing or ambiguous')
        source = matches[0]
        require(source['resource'] == lookup['source_resource'], f'{doc}: source URI changed')
        require(source.get('x-wasm-source-id') == lookup['global_source_id'], f'{doc}: global source ID changed')
        footnote = re.search(rf'^\[\^{re.escape(expected)}\]:.*$', body, flags=re.MULTILINE)
        require(footnote and source['resource'] in footnote[0], f'{doc}: source footnote unresolved')
        primary = lookup['exact_lookup']
        require(primary.get('versioned_url') or primary.get('upstream_url'), f'{doc}: exact primary source missing')
        print(f'PASS {lookup["id"]}: {lookup["document"]} {identifier} {expected} {source["resource"]}')


def consume_tinygo(receipt, case, version):
    lookup = next(lookup for lookup in receipt['lookups'] if lookup['id'] == case)
    if lookup['status'] != 'verified' or lookup['requested_version'] != version:
        raise ValueError(f'{case} is {lookup["status"]} for requested {version}. The receipt supplies no build flags.')
    return lookup['build_flags']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--skill', type=Path, default=WORKSPACE / 'content/skills/wasm-reference')
    parser.add_argument('--view', type=Path, help='Byte-identical disposable copy of the complete OKF root')
    parser.add_argument('--consume', choices=['tinygo-reactor', 'unknown-tinygo-version'])
    parser.add_argument('--installed-version')
    args = parser.parse_args()
    canonical = WORKSPACE / 'content/skills/wasm-engineering/docs/refs'
    examples = WORKSPACE / 'content/skills/wasm-engineering/examples'
    receipt = json.loads((QA / 'receipts/lookups.json').read_text())
    if args.view:
        require(files(canonical) == files(args.view), 'Disposable corpus differs from the canonical corpus')
        print(f'PASS complete corpus hash comparison ({len(files(args.view))} files)')
    check_navigation(args.skill, canonical, examples)
    check_citations(args.skill / 'docs/refs', receipt)
    if args.view:
        check_citations(args.view, receipt)
    if args.consume:
        print(json.dumps(consume_tinygo(receipt, args.consume, args.installed_version)))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError) as error:
        sys.exit(f'FAIL {error}')
