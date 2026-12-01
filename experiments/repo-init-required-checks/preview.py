#!/usr/bin/env python3
"""Experimental GitHub.com required-check inventory; never applies settings.

This read-only inventory is deliberately incapable of declaring a cutover ready.
It is not the #869 skill, an authorization grant, or a complete rules inventory.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import os
import re
import selectors
import subprocess
import sys
import time
from urllib.parse import parse_qsl, quote, urlsplit

MAX_BYTES = 8 * 1024 * 1024
MAX_SECONDS = 30
MAX_TOTAL_SECONDS = 60
MAX_REQUESTS = 250
MAX_PAGES = 50
MAX_SUITES = 200
MAX_ROWS = 5000
REPOSITORY = re.compile(r'^[A-Za-z0-9](?:[A-Za-z0-9_.-]{0,98})/[A-Za-z0-9_.-]{1,100}$')
SHA = re.compile(r'^[0-9a-f]{40}$')


class Unavailable(Exception):
    """A read or validation could not be established."""


def _run_bounded(command, *, deadline=None, byte_limit=None):
    """Bound child output while reading it and terminate stalled processes."""
    if byte_limit is None:
        byte_limit = MAX_BYTES
    if type(byte_limit) is not int or byte_limit < 1:
        raise Unavailable('Inventory response bytes exceeded')
    byte_limit = min(byte_limit, MAX_BYTES)
    now = time.monotonic()
    deadline = min(deadline, now + MAX_SECONDS) if deadline is not None else now + MAX_SECONDS
    if deadline <= now:
        raise Unavailable('Inventory deadline exceeded')
    try:
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, bufsize=0)
    except OSError:
        raise Unavailable('GitHub read unavailable') from None
    data = bytearray()
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not selector.select(remaining):
                    raise Unavailable('GitHub read timed out')
                chunk = os.read(process.stdout.fileno(), min(65536, byte_limit + 1 - len(data)))
                if not chunk:
                    break
                data.extend(chunk)
                if len(data) > byte_limit:
                    raise Unavailable('response exceeds bound')
        remaining = deadline - time.monotonic()
        if remaining <= 0 or process.wait(timeout=remaining) != 0:
            raise Unavailable('GitHub read unavailable')
        return bytes(data)
    except (OSError, ValueError, subprocess.SubprocessError):
        raise Unavailable('GitHub read unavailable') from None
    finally:
        if process.poll() is None:
            try:
                process.kill()
                process.wait(timeout=2)
            except (OSError, subprocess.SubprocessError):
                pass
        if process.stdout is not None:
            process.stdout.close()


def no_duplicate_keys(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError('duplicate JSON key')
        value[key] = item
    return value


class GitHubReader:
    """GET-only `gh` adapter with bounded, checked explicit pagination.

    Initial URLs are fixed to api.github.com. The gh executable, its config,
    credentials, TLS and any redirects it follows remain trusted dependencies.
    """
    def __init__(self, expected_repo_id, executable='gh'):
        if not positive(expected_repo_id):
            raise ValueError('Expected positive repository ID required')
        self.repo_id = expected_repo_id
        self.executable = executable
        self.deadline = time.monotonic() + MAX_TOTAL_SECONDS
        self.requests = 0
        self.bytes = 0

    def _call(self, path, *, include=False):
        if (not isinstance(path, str) or not path.startswith('repos/') or '\n' in path or '\r' in path
                or '#' in path or time.monotonic() >= self.deadline or self.requests >= MAX_REQUESTS
                or self.bytes >= MAX_BYTES):
            raise Unavailable('Invalid path or inventory deadline/request bound exceeded')
        command = [self.executable, 'api', '--hostname', 'github.com', '--method', 'GET']
        if include:
            command.append('--include')
        command.append('https://api.github.com/' + path)
        self.requests += 1
        try:
            raw = _run_bounded(command, deadline=self.deadline, byte_limit=MAX_BYTES - self.bytes)
        except Unavailable:
            raise Unavailable('GitHub read unavailable') from None
        self.bytes += len(raw)
        if self.bytes > MAX_BYTES:
            raise Unavailable('Inventory response bytes exceeded')
        return raw

    @staticmethod
    def _json(raw):
        try:
            return json.loads(raw, object_pairs_hook=no_duplicate_keys)
        except (UnicodeError, ValueError, RecursionError):
            raise Unavailable('Invalid GitHub response') from None

    def one(self, path):
        return self._json(self._call(path))

    def _next_page(self, path, number, headers):
        # GitHub may canonicalize /repos/owner/name/... to
        # /repositories/<numeric-ID>/... in Link headers.
        request = urlsplit(path)
        parts = request.path.split('/', 3)
        if len(parts) != 4 or parts[0] != 'repos':
            raise Unavailable('Invalid paginated endpoint')
        allowed_paths = {'/' + request.path, f'/repositories/{self.repo_id}/{parts[3]}'}
        try:
            expected_query = parse_qsl(request.query, keep_blank_values=True, strict_parsing=True)
        except ValueError:
            raise Unavailable('Invalid pagination query') from None
        if (not expected_query or any(k == 'page' for k, _ in expected_query)
                or len({k for k, _ in expected_query}) != len(expected_query)
                or ('per_page', '100') not in expected_query):
            raise Unavailable('Invalid pagination query')
        links = [line.split(':', 1)[1].strip() for line in headers[1:]
                 if line.lower().startswith('link:')]
        next_page, last_page, relations = None, None, set()
        for entry in ','.join(links).split(',') if links else []:
            match = re.fullmatch(r'\s*<([^>]+)>\s*;\s*rel="(first|prev|next|last)"\s*', entry)
            if match is None:
                raise Unavailable('Malformed pagination link')
            url, relation = match.groups()
            if relation in relations:
                raise Unavailable('Duplicate pagination relation')
            relations.add(relation)
            parsed = urlsplit(url)
            try:
                query = parse_qsl(parsed.query, keep_blank_values=True, strict_parsing=True)
                values = [value for key, value in query if key == 'page']
                page = int(values[0]) if len(values) == 1 and re.fullmatch(r'[1-9][0-9]*', values[0]) else 0
            except (ValueError, IndexError):
                raise Unavailable('Malformed pagination link') from None
            if (parsed.scheme != 'https' or parsed.netloc != 'api.github.com' or parsed.fragment
                    or parsed.path not in allowed_paths or page < 1 or page > MAX_PAGES
                    or sorted((k, v) for k, v in query if k != 'page') != sorted(expected_query)):
                raise Unavailable('Untrusted pagination link')
            if relation == 'next':
                if next_page is not None or page != number + 1:
                    raise Unavailable('Ambiguous pagination sequence')
                next_page = page
            elif relation == 'last':
                if page <= number:
                    raise Unavailable('Inconsistent pagination sequence')
                last_page = page
            elif ((relation == 'prev' and page != number - 1)
                  or (relation == 'first' and page != 1)):
                raise Unavailable('Inconsistent pagination sequence')
        if last_page is not None and next_page is None:
            raise Unavailable('Pagination next link missing')
        return next_page

    def pages(self, path):
        values, number = [], 1
        while True:
            if number > MAX_PAGES:
                raise Unavailable('Pagination page limit exceeded')
            separator = '&' if '?' in path else '?'
            raw = self._call(f'{path}{separator}page={number}', include=True)
            head, marker, body = raw.partition(b'\r\n\r\n')
            if not marker:
                head, marker, body = raw.partition(b'\n\n')
            if not marker:
                raise Unavailable('Response headers unavailable')
            try:
                headers = head.decode('iso-8859-1').splitlines()
            except UnicodeError:
                raise Unavailable('Response headers unavailable') from None
            if (not headers or not re.fullmatch(r'HTTP/\S+ 200(?: .*)?', headers[0])
                    or any(not line or line[0].isspace() or ':' not in line for line in headers[1:])):
                raise Unavailable('Response headers invalid')
            page_value = self._json(body)
            values.append(page_value)
            next_page = self._next_page(path, number, headers)
            if next_page is None:
                # Array endpoints lack total_count. An exactly full final page
                # without a next link is indistinguishable from a lost link.
                if isinstance(page_value, list) and len(page_value) >= 100:
                    raise Unavailable('Full terminal array page is ambiguous')
                return values
            number = next_page


def positive(value):
    return type(value) is int and value > 0


def paged_arrays(pages):
    if not isinstance(pages, list) or not pages or len(pages) > MAX_PAGES:
        raise Unavailable('pagination unavailable')
    rows = []
    for page in pages:
        if not isinstance(page, list) or len(page) > 100:
            raise Unavailable('invalid list page')
        rows.extend(page)
        if len(rows) > MAX_ROWS:
            raise Unavailable('row bound exceeded')
    return rows


def paged_objects(pages, key):
    if not isinstance(pages, list) or not pages or len(pages) > MAX_PAGES:
        raise Unavailable('pagination unavailable')
    rows, count = [], None
    for page in pages:
        if not isinstance(page, dict) or type(page.get('total_count')) is not int or page['total_count'] < 0:
            raise Unavailable('invalid page count')
        items = page.get(key)
        if not isinstance(items, list) or len(items) > 100:
            raise Unavailable('invalid object page')
        if count is None:
            count = page['total_count']
        elif count != page['total_count']:
            raise Unavailable('page count changed')
        rows.extend(items)
        if len(rows) > MAX_ROWS:
            raise Unavailable('row bound exceeded')
    if len(rows) != count:
        raise Unavailable('pagination incomplete')
    return rows


def _repo(value, expected_id, expected_name):
    if (not isinstance(value, dict) or type(value.get('id')) is not int or value['id'] != expected_id
            or not isinstance(value.get('full_name'), str)
            or value['full_name'].casefold() != expected_name.casefold()
            or not isinstance(value.get('default_branch'), str) or not value['default_branch']):
        raise Unavailable('repository identity mismatch')
    return {'id': value['id'], 'full_name': value['full_name'], 'default_branch': value['default_branch']}


def _branch(value, branch):
    if not isinstance(value, dict) or value.get('name') != branch or not isinstance(value.get('commit'), dict):
        raise Unavailable('branch identity mismatch')
    sha = value['commit'].get('sha')
    if not isinstance(sha, str) or not SHA.fullmatch(sha):
        raise Unavailable('branch SHA unavailable')
    return sha


def _checks(protection):
    if not isinstance(protection, dict) or 'required_status_checks' not in protection:
        raise Unavailable('classic protection unavailable')
    required = protection['required_status_checks']
    if required is None:
        return {'strict': None, 'checks': []}
    if not isinstance(required, dict) or type(required.get('strict')) is not bool:
        raise Unavailable('classic checks unavailable')
    checks, contexts = required.get('checks'), required.get('contexts')
    if not isinstance(checks, list) or not isinstance(contexts, list):
        raise Unavailable('classic checks unavailable')
    normalized = []
    for item in checks:
        if not isinstance(item, dict) or not isinstance(item.get('context'), str) or not item['context']:
            raise Unavailable('classic check invalid')
        app = item.get('app_id')
        if app is not None and not (type(app) is int and (app > 0 or app == -1)):
            raise Unavailable('classic check app invalid')
        normalized.append({'context': item['context'], 'app_id': app})
    names = [item['context'] for item in normalized]
    if (any(not isinstance(name, str) or not name for name in contexts)
            or len(names) != len(set(names)) or len(contexts) != len(set(contexts))
            or set(names) != set(contexts)):
        raise Unavailable('classic check identities ambiguous')
    return {'strict': required['strict'], 'checks': normalized}


def _rules(pages):
    rows = paged_arrays(pages)
    result = []
    for row in rows:
        if (not isinstance(row, dict) or not isinstance(row.get('type'), str)
                or not positive(row.get('ruleset_id')) or not isinstance(row.get('ruleset_source'), str)):
            raise Unavailable('effective rule invalid')
        entry = {'type': row['type'], 'ruleset_id': row['ruleset_id'],
                 'ruleset_source': row['ruleset_source']}
        if row['type'] == 'required_status_checks':
            params = row.get('parameters')
            values = params.get('required_status_checks') if isinstance(params, dict) else None
            if not isinstance(values, list):
                raise Unavailable('required rule checks invalid')
            items = []
            for value in values:
                if not isinstance(value, dict) or not isinstance(value.get('context'), str) or not value['context']:
                    raise Unavailable('required rule check invalid')
                app = value.get('integration_id')
                if app is not None and not positive(app):
                    raise Unavailable('required rule app invalid')
                items.append({'context': value['context'], 'app_id': app})
            if len({(item['context'], item['app_id']) for item in items}) != len(items):
                raise Unavailable('duplicate required rule checks')
            entry['checks'] = items
        result.append(entry)
    return result


def _rulesets(pages):
    rows = paged_arrays(pages)
    output, ids = [], set()
    for row in rows:
        if (not isinstance(row, dict) or not positive(row.get('id')) or row['id'] in ids
                or not isinstance(row.get('name'), str) or not row['name']
                or row.get('target') not in ('branch', 'tag', 'push')
                or row.get('enforcement') not in ('active', 'evaluate', 'disabled')
                or not isinstance(row.get('source'), str) or not isinstance(row.get('source_type'), str)):
            raise Unavailable('ruleset summary invalid')
        ids.add(row['id'])
        output.append({key: row[key] for key in ('id', 'name', 'target', 'enforcement', 'source', 'source_type')})
    return output


def _checks_and_statuses(reader, prefix, sha):
    suites = paged_objects(reader.pages(f'{prefix}/commits/{sha}/check-suites?per_page=100'), 'check_suites')
    if len(suites) > MAX_SUITES:
        raise Unavailable('suite bound exceeded')
    ids, runs = set(), []
    for suite in suites:
        if not isinstance(suite, dict) or not positive(suite.get('id')) or suite['id'] in ids or suite.get('head_sha') != sha:
            raise Unavailable('check suite inconsistent')
        ids.add(suite['id'])
        rows = paged_objects(reader.pages(f'{prefix}/check-suites/{suite["id"]}/check-runs?filter=all&per_page=100'), 'check_runs')
        for row in rows:
            app = row.get('app') if isinstance(row, dict) else None
            if (not isinstance(row, dict) or not positive(row.get('id')) or row.get('head_sha') != sha
                    or not isinstance(row.get('name'), str) or not row['name']
                    or not isinstance(app, dict) or not positive(app.get('id'))
                    or row.get('status') not in ('queued', 'in_progress', 'completed', 'waiting', 'requested', 'pending')
                    or row.get('conclusion') not in (None, 'action_required', 'cancelled', 'failure', 'neutral',
                                                       'skipped', 'stale', 'startup_failure', 'success', 'timed_out')
                    or (row['status'] == 'completed') != (row.get('conclusion') is not None)):
                raise Unavailable('check run inconsistent')
            runs.append({'id': row['id'], 'name': row['name'], 'app_id': app['id'],
                         'status': row['status'], 'conclusion': row.get('conclusion')})
            if len(runs) > MAX_ROWS:
                raise Unavailable('check run bound exceeded')
    if len({item['id'] for item in runs}) != len(runs):
        raise Unavailable('duplicate check run id')
    statuses = paged_arrays(reader.pages(f'{prefix}/commits/{sha}/statuses?per_page=100'))
    normalized = []
    for item in statuses:
        actor = item.get('creator') if isinstance(item, dict) else None
        if (not isinstance(item, dict) or not positive(item.get('id'))
                or not isinstance(item.get('context'), str) or not item['context']
                or item.get('state') not in ('error', 'failure', 'pending', 'success')
                or not isinstance(actor, dict) or not positive(actor.get('id'))
                or not isinstance(actor.get('type'), str)):
            raise Unavailable('commit status inconsistent')
        normalized.append({'id': item['id'], 'context': item['context'], 'state': item['state'],
                           'creator_id': actor['id'], 'creator_type': actor['type']})
    if len({item['id'] for item in normalized}) != len(normalized):
        raise Unavailable('duplicate commit status id')
    collisions = sorted({item['name'] for item in runs} & {item['context'] for item in normalized})
    repeated_checks = sorted(name for name, count in Counter(item['name'] for item in runs).items() if count > 1)
    repeated_statuses = sorted(name for name, count in Counter(item['context'] for item in normalized).items() if count > 1)
    return {'check_runs': runs, 'commit_statuses': normalized, 'cross_type_collisions': collisions,
            'repeated_check_names': repeated_checks, 'repeated_status_contexts': repeated_statuses}


def collect(reader, name, expected_id, branch):
    """Gather bounded reads; always report BLOCKED because authority is external."""
    if (not isinstance(name, str) or not REPOSITORY.fullmatch(name)
            or any(part in ('.', '..') for part in name.split('/')) or not positive(expected_id)
            or not isinstance(branch, str) or not branch or len(branch) > 255
            or branch.startswith(('-', '.', '/')) or branch.endswith(('.', '/'))
            or '..' in branch or '@{' in branch or '//' in branch or branch.endswith('.lock')
            or any(part.startswith('.') or part.endswith('.lock') for part in branch.split('/'))
            or any(ord(c) < 33 or ord(c) == 127 or c in '~^:?*[\\' for c in branch)):
        raise ValueError('Invalid repository, numeric ID or branch')
    prefix = 'repos/' + '/'.join(quote(part, safe='') for part in name.split('/'))
    branch_path = quote(branch, safe='')
    blockers = [
        'Inventory is not cutover authorization or a verified single-writer window',
        'Classic-rule precedence, sibling refs, and complete bypass inventory require independent review',
        'Protected-event pass, real failure, and legitimate exclusion evidence is not verified',
        'Replacement read-back and the decision to retire any incumbent are not established',
    ]
    result = {'schema': 'repo-init-required-check-inventory/v1', 'status': 'BLOCKED',
              'scope': 'non-atomic read-only inventory, not a settings preview or approval',
              'repository': None, 'branch': branch, 'observed_sha': None, 'classic': None,
              'effective_rules': None, 'rulesets': None, 'checks_at_branch_tip': None, 'blockers': blockers}

    def section(label, function):
        try:
            return function()
        except (Unavailable, KeyError, TypeError, ValueError, RecursionError):
            blockers.append(label + ' unavailable, inconsistent, or incomplete')
            return None

    repo = section('repository', lambda: _repo(reader.one(prefix), expected_id, name))
    result['repository'] = repo
    if repo is None:
        # Do not collect dependent observations for an unbound target.
        return result
    if repo['default_branch'] != branch:
        blockers.append('Target is not the observed default branch; scope requires separate review')
    sha = section('branch', lambda: _branch(reader.one(f'{prefix}/branches/{branch_path}'), branch))
    result['observed_sha'] = sha
    result['classic'] = section('classic protection', lambda: _checks(reader.one(f'{prefix}/branches/{branch_path}/protection')))
    result['effective_rules'] = section('effective rules', lambda: _rules(reader.pages(f'{prefix}/rules/branches/{branch_path}?per_page=100')))
    result['rulesets'] = section('repository and inherited rulesets', lambda: _rulesets(reader.pages(f'{prefix}/rulesets?includes_parents=true&per_page=100')))
    if sha is not None:
        result['checks_at_branch_tip'] = section('branch-tip checks and statuses', lambda: _checks_and_statuses(reader, prefix, sha))
        observed = result['checks_at_branch_tip']
        if observed is not None and any(observed[key] for key in ('cross_type_collisions', 'repeated_check_names',
                                                                   'repeated_status_contexts')):
            blockers.append('Duplicate or same-name checks and statuses require independent investigation')
    end_repo = section('repository recheck', lambda: _repo(reader.one(prefix), expected_id, name))
    end_sha = section('branch recheck', lambda: _branch(reader.one(f'{prefix}/branches/{branch_path}'), branch))
    if repo is None or end_repo != repo or sha is None or end_sha != sha:
        blockers.append('Target identity or branch SHA changed during non-atomic reads')
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repository', required=True, help='owner/name on GitHub.com')
    parser.add_argument('--repository-id', required=True, type=int, help='expected numeric repository ID')
    parser.add_argument('--branch', required=True, help='exact branch name to inventory')
    args = parser.parse_args(argv)
    try:
        result = collect(GitHubReader(args.repository_id), args.repository, args.repository_id, args.branch)
    except (ValueError, Unavailable):
        print('Inventory blocked: invalid input or reader unavailable', file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 1  # Always blocked: this component cannot authorize or qualify a cutover.


if __name__ == '__main__':
    sys.exit(main())
