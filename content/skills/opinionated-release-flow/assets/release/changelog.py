"""Read-only Git-cliff preview for an independently reviewed commit range.

This bounded message subset is not the #847 verifier or release authorization.
Unsupported histories, ownership boundaries, and messages fail closed.
"""
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile


class ChangelogBlocked(ValueError):
    pass


START = b'<!-- repo-init:release-notes:start -->\n'
END = b'<!-- repo-init:release-notes:end -->\n'
CATEGORIES = ('Added', 'Changed', 'Deprecated', 'Removed', 'Fixed', 'Security')
MAX_FILE = 1024 * 1024
MAX_COMMITS = 500


def _require(value, message):
    if not value:
        raise ChangelogBlocked(message)


def _sha(value, length=40):
    return type(value) is str and re.fullmatch('[0-9a-f]{%d}' % length, value) is not None


def _run(argv, cwd, env, *, input_bytes=None):
    try:
        result = subprocess.run(argv, cwd=cwd, env=env, input=input_bytes, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=30, check=True)
        _require(len(result.stdout) <= 32 * 1024 * 1024, 'Git history exceeds preview limit')
        return result.stdout
    except ChangelogBlocked:
        raise
    except (OSError, subprocess.SubprocessError):
        raise ChangelogBlocked('Git or Git-cliff could not inspect this range') from None


def _environment():
    return {'PATH': os.defpath, 'LC_ALL': 'C', 'GIT_CONFIG_NOSYSTEM': '1',
            'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_NO_REPLACE_OBJECTS': '1',
            'GIT_TERMINAL_PROMPT': '0'}


def _git(root, *args, input_bytes=None):
    return _run(['/usr/bin/git', '-C', str(root), *args], root, _environment(), input_bytes=input_bytes)


def _history(root, baseline, head):
    _require(_sha(baseline) and _sha(head) and baseline != head, 'Exact distinct commit IDs are required')
    _require(_git(root, 'rev-parse', '--is-shallow-repository').strip() == b'false',
             'Shallow history cannot establish the range')
    for value in (baseline, head):
        _require(_git(root, 'rev-parse', '--verify', value + '^{commit}').strip().decode('ascii') == value,
                 'Commit does not resolve exactly')
    _git(root, 'merge-base', '--is-ancestor', baseline, head)
    lines = _git(root, 'rev-list', '--reverse', '--parents', '--max-count=' + str(MAX_COMMITS + 1),
                 baseline + '..' + head).decode('ascii').splitlines()
    _require(0 < len(lines) <= MAX_COMMITS, 'Empty or oversized release range')
    ids = []
    for line in lines:
        parts = line.split()
        _require(len(parts) == 2 and all(_sha(p) for p in parts),
                 'Merge commits or malformed history need an owner decision')
        ids.append(parts[0])
    _require(len(set(ids)) == len(ids), 'Duplicate history entry')
    sizes = _git(root, 'cat-file', '--batch-check=%(objectname) %(objecttype) %(objectsize)',
                 input_bytes=('\n'.join(ids) + '\n').encode('ascii')).decode('ascii').splitlines()
    _require(len(sizes) == len(ids), 'Commit inventory incomplete')
    for expected, row in zip(ids, sizes):
        parts = row.split()
        _require(len(parts) == 3 and parts[0] == expected and parts[1] == 'commit'
                 and parts[2].isdigit() and 0 < int(parts[2]) <= 65536,
                 'Commit exceeds supported bounds')
    return ids


def _snapshot_executable(path, expected_digest, directory):
    _require(type(path) is str and os.path.isabs(path) and _sha(expected_digest, 64),
             'A pinned Git-cliff executable and digest are required')
    try:
        source = Path(path).resolve(strict=True)
        info = source.stat()
        _require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= 150 * 1024 * 1024,
                 'Git-cliff executable is unavailable')
        target = Path(directory) / 'git-cliff'
        with source.open('rb') as src, target.open('xb') as dst:
            digest = hashlib.sha256()
            while True:
                part = src.read(1024 * 1024)
                if not part:
                    break
                digest.update(part)
                dst.write(part)
        _require(digest.hexdigest() == expected_digest, 'Git-cliff executable digest differs')
        target.chmod(0o700)
        return target
    except ChangelogBlocked:
        raise
    except OSError:
        raise ChangelogBlocked('Git-cliff executable is unavailable') from None


def _extract(commit):
    """Parse a deliberately narrow line-oriented subset of squash messages."""
    _require(type(commit) is str and len(commit.encode('utf-8')) <= 65536 and '\r' not in commit
             and '\x00' not in commit and '<!-- repo-init:release-notes:' not in commit,
             'Unsupported commit message')
    lines = commit.strip().split('\n')
    _require(len(lines) >= 4 and re.fullmatch(r'(feat|fix|docs|chore|refactor|test|perf|build|ci|style|revert)(?:\([A-Za-z0-9._/-]+\))?!?: .+', lines[0]),
             'Unsupported commit header')
    _require(lines[-1].startswith('ref: '), 'A final ref trailer is required')
    ref = lines[-1][5:]
    _require(re.fullmatch(r'(?:#[1-9][0-9]*|[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+#[1-9][0-9]*)', ref),
             'The ref trailer is outside the supported subset')
    groups = {name: [] for name in CATEGORIES}
    section = None
    breaking = []
    for line in lines[1:-1]:
        if not line:
            continue
        if line.startswith('### ') and line[4:] in groups:
            section = line[4:]
        elif line.startswith('- ') and section and line[2:].strip():
            groups[section].append(line[2:].strip())
        elif line.startswith('BREAKING CHANGE: ') and line[17:].strip():
            breaking.append(line[17:].strip())
            section = None
        else:
            raise ChangelogBlocked('Commit body needs an owner-reviewed parser')
    _require(any(groups.values()), 'Commit has no supported changelog entry')
    is_breaking = bool(re.match(r'^[^:]+!: ', lines[0]))
    _require(not is_breaking or breaking, 'Breaking header needs an explicit breaking description')
    return groups, breaking, ref


def render(repo_root, baseline, head, version, render_date, executable, executable_sha256, config_bytes):
    """Return deterministic notes; caller separately authorizes all inputs.

    No commits are silently skipped. Housekeeping requires a separately
    authenticated exclusion adapter which this preview does not provide.
    """
    _require(type(repo_root) is str and os.path.isabs(repo_root) and os.path.isdir(repo_root),
             'An absolute repository root is required')
    _require(type(version) is str and re.fullmatch(r'v(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)', version),
             'A stable semantic version is required')
    try:
        _require(type(render_date) is str and len(render_date) == 10
                 and datetime.date.fromisoformat(render_date).isoformat() == render_date,
                 'An explicit ISO render date is required')
    except ValueError:
        raise ChangelogBlocked('An explicit ISO render date is required') from None
    _require(type(config_bytes) is bytes and 0 < len(config_bytes) <= 65536, 'Reviewed Git-cliff config unavailable')
    ids = _history(repo_root, baseline, head)
    with tempfile.TemporaryDirectory(prefix='repo-init-git-cliff-') as tmp:
        binary = _snapshot_executable(executable, executable_sha256, tmp)
        config = Path(tmp) / 'cliff.toml'
        config.write_bytes(config_bytes)
        version_out = _run([str(binary), '--version'], repo_root, _environment()).decode('utf-8').strip()
        _require(version_out == 'git-cliff 2.14.2', 'Unsupported Git-cliff version')
        raw = _run([str(binary), '--offline', '--no-exec', '--config', str(config), '--repository',
                    repo_root, '--context', baseline + '..' + head], repo_root, _environment())
    try:
        contexts = json.loads(raw.decode('utf-8'))
        _require(type(contexts) is list, 'Unexpected Git-cliff context')
        commits = {}
        for release in contexts:
            _require(type(release) is dict and type(release.get('commits')) is list,
                     'Incomplete Git-cliff context')
            for commit in release['commits']:
                _require(type(commit) is dict and _sha(commit.get('id')) and commit['id'] not in commits
                         and type(commit.get('raw_message')) is str, 'Ambiguous Git-cliff commit')
                commits[commit['id']] = commit['raw_message']
        _require(set(commits) == set(ids), 'Git-cliff omitted or added a commit')
    except (ValueError, UnicodeError):
        raise ChangelogBlocked('Invalid Git-cliff context') from None
    groups = {name: [] for name in CATEGORIES}
    breaking = []
    for sha in ids:
        commit_data = _git(repo_root, 'cat-file', 'commit', sha)
        _require(b'\n\n' in commit_data, 'Git commit message unavailable')
        try:
            original = commit_data.split(b'\n\n', 1)[1].decode('utf-8').rstrip('\n')
        except UnicodeError:
            raise ChangelogBlocked('Commit message is not UTF-8') from None
        _require(commits[sha].rstrip('\n') == original, 'Git-cliff changed the commit message')
        parsed, changes, ref = _extract(commits[sha])
        for category in CATEGORIES:
            groups[category].extend('- ' + entry + ' (ref: ' + ref + ')' for entry in parsed[category])
        breaking.extend('- ' + change + ' (ref: ' + ref + ')' for change in changes)
    rows = ['## ' + version + ' - ' + render_date, '']
    if breaking:
        rows.extend(['### Breaking changes', *breaking, ''])
    for category in CATEGORIES:
        if groups[category]:
            rows.extend(['### ' + category, *groups[category], ''])
    notes = ('\n'.join(rows).rstrip() + '\n').encode('utf-8')
    _require(len(notes) <= MAX_FILE, 'Release notes exceed preview limit')
    return {'notes': notes, 'notes_sha256': hashlib.sha256(notes).hexdigest(), 'baseline': baseline,
            'head': head, 'version': version, 'render_date': render_date, 'commits': tuple(ids),
            'git_cliff_version': version_out, 'git_cliff_sha256': executable_sha256,
            'config_sha256': hashlib.sha256(config_bytes).hexdigest()}


def reconcile(current, notes):
    """Return proposed bytes and status, preserving bytes outside owned markers."""
    _require(current is None or type(current) is bytes, 'Invalid changelog bytes')
    _require(type(notes) is bytes and 0 < len(notes) <= MAX_FILE and notes.endswith(b'\n')
             and b'<!--' not in notes and b'-->' not in notes
             and b'repo-init:release-notes:' not in notes and b'\r' not in notes and b'\x00' not in notes,
             'Invalid proposed release notes')
    try:
        notes.decode('utf-8')
        if current is None:
            current = b'# Changelog\n\n' + START + END
            missing = True
        else:
            missing = False
            _require(len(current) <= MAX_FILE and b'\r' not in current and b'\x00' not in current,
                     'Changelog is not supported UTF-8 with LF line endings')
            current.decode('utf-8')
        _require(current.count(b'repo-init:release-notes:') == 2
                 and current.count(START) == 1 and current.count(END) == 1,
                 'Changelog needs exactly one reviewed managed section')
        begin = current.index(START)
        end = current.index(END)
        _require((begin == 0 or current[begin - 1:begin] == b'\n')
                 and (end == 0 or current[end - 1:end] == b'\n') and end >= begin + len(START),
                 'Changelog section markers are ambiguous')
        # A marker inside a Markdown fenced block is not an ownership boundary.
        for boundary in (begin, end):
            fence = None
            prefix = current[:boundary].decode('utf-8')
            inside_comment = False
            for marker in re.finditer(r'<!--|-->', prefix):
                if marker.group() == '<!--':
                    _require(not inside_comment, 'Nested changelog comment is ambiguous')
                    inside_comment = True
                else:
                    _require(inside_comment, 'Unmatched changelog comment is ambiguous')
                    inside_comment = False
            _require(not inside_comment, 'Changelog marker is inside an HTML comment')
            for line in prefix.splitlines():
                match = re.match(r'^ {0,3}(`{3,}|~{3,})', line)
                if match:
                    mark = match.group(1)
                    if fence is None:
                        fence = mark
                    elif mark[0] == fence[0] and len(mark) >= len(fence):
                        fence = None
            _require(fence is None, 'Changelog marker is inside a fenced block')
        heading = rb'(?m)^## (v(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)) - [0-9]{4}-[0-9]{2}-[0-9]{2}\n'
        expected = re.match(heading, notes)
        _require(expected is not None and len(list(re.finditer(heading, notes))) == 1,
                 'Release notes heading is invalid')
        owned = current[begin + len(START):end]
        _require(b'<!--' not in owned and b'-->' not in owned,
                 'Commented managed history needs an owner decision')
        _require(not re.search(rb'(?m)^ {0,3}(?:`{3,}|~{3,})', owned),
                 'Fenced managed history needs an owner decision')
        matches = list(re.finditer(heading, owned))
        _require(not owned or (matches and matches[0].start() == 0), 'Managed history is ambiguous')
        versions = [m.group(1) for m in matches]
        _require(len(versions) == len(set(versions)), 'Duplicate managed release version')
        if expected.group(1) in versions:
            index = versions.index(expected.group(1))
            first = matches[index].start()
            last = matches[index + 1].start() if index + 1 < len(matches) else len(owned)
            owned = owned[:first] + notes + owned[last:]
        else:
            owned = notes + owned
        proposed = current[:begin + len(START)] + owned + current[end:]
        _require(len(proposed) <= MAX_FILE, 'Proposed changelog exceeds preview limit')
        return ('create' if missing else 'reuse' if proposed == current else 'edit'), proposed
    except UnicodeError:
        raise ChangelogBlocked('Changelog is not supported UTF-8') from None


def verify_reviewed_notes(notes, expected_sha256):
    """Compare regenerated bytes with an independently reviewed digest."""
    _require(type(notes) is bytes and _sha(expected_sha256, 64), 'Reviewed notes digest unavailable')
    _require(hashlib.sha256(notes).hexdigest() == expected_sha256, 'Reviewed release notes changed')
    return True
