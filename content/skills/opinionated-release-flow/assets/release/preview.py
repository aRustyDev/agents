"""Read-only preview of the release-flow skill's selected file contributions.

This is a narrow whole-file reconciler, not a release authorizer or an apply
operation. Missing templates and conflicting destinations are blocked.
Changelog rendering needs an explicit range and pinned Git-cliff executable.
The same entry point is used for standalone and guided invocations.
"""
import argparse
import errno
import hashlib
import json
import os
from pathlib import Path
import stat

import changelog


class PreviewError(ValueError):
    """The review selection or repository root could not be safely read."""


MAX_FILE = 1024 * 1024
# (template ID, skill asset path, repository destination, verification argv)
CONTRIBUTIONS = {
    'release/proposal': ('workflows/release-proposal.yml', '.github/workflows/release-proposal.yml',
                         ('actionlint', '.github/workflows/release-proposal.yml')),
    'release/observer': ('workflows/release-pr-observer.yml', '.github/workflows/release-pr-observer.yml',
                         ('actionlint', '.github/workflows/release-pr-observer.yml')),
    'release/candidate': ('workflows/release-candidate.yml', '.github/workflows/release-candidate.yml',
                          ('actionlint', '.github/workflows/release-candidate.yml')),
    'release/stable': ('workflows/release-stable.yml', '.github/workflows/release-stable.yml',
                       ('actionlint', '.github/workflows/release-stable.yml')),
    'release/git-cliff': ('git-cliff/cliff.toml', 'cliff.toml',
                          ('git-cliff', '--config', 'cliff.toml', '--unreleased')),
    'release/changelog': ('git-cliff/managed-section.md', 'CHANGELOG.md',
                          ('git-cliff', '--config', 'cliff.toml', '--unreleased')),
}


def _path_parts(path):
    if (not isinstance(path, str) or not path or len(path) > 512 or '\\' in path
            or any(ord(c) < 32 or ord(c) == 127 for c in path)
            or path.startswith('/') or any(part in ('', '.', '..') for part in path.split('/'))):
        raise PreviewError('Unsafe relative path')
    return path.split('/')


def _read_relative(root_fd, path):
    """Open only ordinary in-root files, without following any path symlink."""
    parts = _path_parts(path)
    if not hasattr(os, 'O_NOFOLLOW') or not hasattr(os, 'O_DIRECTORY'):
        raise PreviewError('Safe file inspection is unavailable')
    current = os.dup(root_fd)
    try:
        for part in parts[:-1]:
            try:
                next_fd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=current)
            except OSError as exc:
                if exc.errno == errno.ENOENT:
                    return None
                raise PreviewError('Unsafe or unreadable path') from None
            os.close(current)
            current = next_fd
        try:
            fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=current)
        except OSError as exc:
            if exc.errno == errno.ENOENT:
                return None
            raise PreviewError('Unsafe or unreadable path') from None
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_FILE:
                raise PreviewError('Destination is not a bounded regular file')
            result = bytearray()
            while len(result) <= MAX_FILE:
                block = os.read(fd, min(65536, MAX_FILE + 1 - len(result)))
                if not block:
                    break
                result.extend(block)
            after = os.fstat(fd)
            identity = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
            if len(result) > MAX_FILE or len(result) != info.st_size or identity(info) != identity(after):
                raise PreviewError('File changed or exceeded preview limit')
            return bytes(result)
        finally:
            os.close(fd)
    finally:
        os.close(current)


def _open_root(root):
    if not isinstance(root, (str, Path)) or not os.path.isabs(root):
        raise PreviewError('An absolute root is required')
    try:
        return os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except (OSError, AttributeError):
        raise PreviewError('Repository or skill asset root is unavailable') from None


def _text(value):
    return (isinstance(value, str) and 0 < len(value) <= 200
            and all(32 <= ord(c) < 127 for c in value))


def _fingerprint(data):
    return None if data is None else {'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()}


def _preview(repo_root, selection, mode, asset_root):
    if (mode not in ('standalone', 'guided') or type(selection) is not dict
            or not {'selected', 'owner', 'origin'} <= set(selection)
            or set(selection) - {'selected', 'owner', 'origin', 'destinations', 'changelog'}
            or type(selection['selected']) is not list or not selection['selected']
            or any(type(item) is not str or item not in CONTRIBUTIONS for item in selection['selected'])
            or len(set(selection['selected'])) != len(selection['selected'])
            or not _text(selection['owner']) or not _text(selection['origin'])):
        raise PreviewError('Invalid reviewed selection')
    changelog_inputs = selection.get('changelog')
    if changelog_inputs is not None and (type(changelog_inputs) is not dict
            or set(changelog_inputs) != {'baseline', 'head', 'version', 'render_date',
                                         'executable', 'executable_sha256'}
            or 'release/changelog' not in selection['selected']):
        raise PreviewError('Invalid changelog selection')
    overrides = selection.get('destinations', {})
    if (type(overrides) is not dict or set(overrides) - set(selection['selected'])
            or any(type(value) is not str for value in overrides.values())):
        raise PreviewError('Invalid reviewed destinations')
    destinations = {}
    for template_id in selection['selected']:
        destination = overrides.get(template_id, CONTRIBUTIONS[template_id][1])
        parts = _path_parts(destination)
        if parts[0] in ('.git', '.agents', '.codex', '.aws'):
            raise PreviewError('Reserved destination')
        destinations[template_id] = destination
    if len(set(destinations.values())) != len(destinations):
        raise PreviewError('Multiple contributions target the same file')
    root_fd = _open_root(repo_root)
    try:
        asset_fd = _open_root(asset_root)
        try:
            records = []
            for template_id in sorted(selection['selected']):
                asset, _, command = CONTRIBUTIONS[template_id]
                destination = destinations[template_id]
                # Verification follows the actual reviewed destination.
                if template_id.startswith('release/') and command[0] == 'actionlint':
                    command = (command[0], destination)
                elif template_id == 'release/git-cliff':
                    command = ('git-cliff', '--version')
                try:
                    current = _read_relative(root_fd, destination)
                    source = _read_relative(asset_fd, asset)
                    current_info, source_info = _fingerprint(current), _fingerprint(source)
                    extra = {}
                    if template_id == 'release/changelog' and changelog_inputs is not None:
                        config = _read_relative(asset_fd, 'git-cliff/cliff.toml')
                        result = changelog.render(str(repo_root), config_bytes=config, **changelog_inputs)
                        status, proposed = changelog.reconcile(current, result.pop('notes'))
                        source_info = _fingerprint(proposed)
                        reason = {'create': 'The managed changelog is absent',
                                  'edit': 'The reviewed managed section differs',
                                  'reuse': 'The reviewed managed section matches'}[status]
                        extra = {'render': result}
                        command = ('python3', str(Path(__file__).resolve()), str(repo_root),
                                   '--owner', selection['owner'], '--origin', selection['origin'],
                                   '--select', template_id,
                                   '--destination', template_id + '=' + destination,
                                   '--changelog-baseline', changelog_inputs['baseline'],
                                   '--changelog-head', changelog_inputs['head'],
                                   '--changelog-version', changelog_inputs['version'],
                                   '--changelog-date', changelog_inputs['render_date'],
                                   '--git-cliff-executable', changelog_inputs['executable'],
                                   '--git-cliff-sha256', changelog_inputs['executable_sha256'])
                        if status != 'reuse':
                            extra['proposed_content'] = proposed.decode('utf-8')
                    elif template_id == 'release/changelog':
                        status, reason = 'blocked', 'A reviewed section-aware changelog adapter is unavailable'
                    elif not source:
                        status, reason = 'blocked', 'The skill template is unavailable or empty'
                    elif current is None:
                        status, reason = 'create', 'The selected whole-file destination is absent'
                    elif current == source:
                        status, reason = 'reuse', 'The destination matches the selected template'
                    else:
                        status, reason = 'blocked', 'Existing content requires a scoped owner decision'
                except changelog.ChangelogBlocked as exc:
                    current_info, source_info = None, None
                    status, reason = 'blocked', str(exc)
                    extra = {}
                except PreviewError:
                    current_info, source_info = None, None
                    status, reason = 'blocked', 'A file path is unsafe or unreadable'
                    extra = {}
                records.append({
                    'capability': 'opinionated-release-flow', 'owner': selection['owner'],
                    'template': template_id, 'variant': 'whole-file' if template_id != 'release/changelog' else 'managed-section',
                    'origin': selection['origin'], 'asset': asset, 'destination': destination,
                    'current': current_info, 'proposed': source_info, 'status': status, 'reason': reason,
                    'verification': {'argv': list(command), 'working_directory': '.'},
                    **extra,
                })
            return {'contributions': records,
                    'changes': [r['destination'] for r in records if r['status'] in ('create', 'edit')]}
        finally:
            os.close(asset_fd)
    finally:
        os.close(root_fd)


def preview(repo_root, selection, *, mode='standalone'):
    """Return one deterministic preview for standalone or guided selection."""
    asset_root = Path(__file__).resolve().parent.parent
    return _preview(repo_root, selection, mode, asset_root)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('repository_root', help='absolute path to the inspected checkout')
    parser.add_argument('--owner', required=True, help='responsible owner, not a secret')
    parser.add_argument('--origin', required=True, help='reviewed selection origin, not a secret')
    parser.add_argument('--select', action='append', required=True, choices=sorted(CONTRIBUTIONS))
    parser.add_argument('--mode', choices=('standalone', 'guided'), default='standalone')
    parser.add_argument('--destination', action='append', default=[], help='selected template=relative path')
    parser.add_argument('--changelog-baseline')
    parser.add_argument('--changelog-head')
    parser.add_argument('--changelog-version')
    parser.add_argument('--changelog-date')
    parser.add_argument('--git-cliff-executable')
    parser.add_argument('--git-cliff-sha256')
    args = parser.parse_args()
    try:
        selection = {'selected': args.select, 'owner': args.owner, 'origin': args.origin}
        if args.destination:
            destinations = {}
            for item in args.destination:
                if '=' not in item:
                    raise PreviewError('Invalid destination')
                template, path = item.split('=', 1)
                if template in destinations:
                    raise PreviewError('Duplicate destination')
                destinations[template] = path
            selection['destinations'] = destinations
        inputs = (args.changelog_baseline, args.changelog_head, args.changelog_version,
                  args.changelog_date, args.git_cliff_executable, args.git_cliff_sha256)
        if any(item is not None for item in inputs):
            if any(item is None for item in inputs):
                raise PreviewError('All changelog inputs are required together')
            selection['changelog'] = dict(zip(('baseline', 'head', 'version', 'render_date',
                                                'executable', 'executable_sha256'), inputs))
        result = preview(args.repository_root, selection, mode=args.mode)
    except PreviewError as exc:
        parser.exit(2, 'Preview blocked: ' + str(exc) + '\n')
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == '__main__':
    main()
