"""Verify immutable GitHub release and exact attested asset bytes.

The pinned GitHub CLI, its trust roots and local filesystem must be separately
qualified and protected. This adapter does not verify stage receipts or grant
write authority; its caller must pass a freshly verified and authorized pair.
It performs read-only checks and does not retry failed CLI calls.
"""
from dataclasses import dataclass, replace as dataclass_replace
import hashlib
import json
import os
from pathlib import Path
import re
import selectors
import stat
import subprocess
import tempfile
import time
from typing import Optional

import github_publisher
import receipt
import release_pair


class VerificationError(RuntimeError):
    """Release identity, immutable state or attestations were not verified."""


@dataclass(frozen=True)
class VerificationPolicy:
    """All values come from independently reviewed configuration, not a receipt."""
    owner: str
    repo: str
    owner_id: int
    repository_id: int
    package_id: int
    release_id: Optional[int]
    tag: str
    tag_object_sha: Optional[str]
    tagger_name: str
    tagger_email: str
    tagger_date: str
    gh_path: str
    gh_sha256: str
    gh_version: str
    gh_config_dir: str
    gh_config_sha256: str
    temp_root: str


def _require(ok):
    if not ok:
        raise VerificationError('Release attestation or readback is not verified')


def _sha_file(path, *, executable=False):
    _require(isinstance(path, str) and _no_controls(path)
             and os.path.isabs(path) and os.path.realpath(path) == path)
    _require(hasattr(os, 'O_NOFOLLOW') and hasattr(os, 'O_NONBLOCK'))
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    fd = os.open(path, flags)
    try:
        info = os.fstat(fd)
        _require(stat.S_ISREG(info.st_mode) and not (info.st_mode & 0o022)
                 and (not executable or bool(info.st_mode & 0o111)) and info.st_size <= 256 * 1024 * 1024)
        digest = hashlib.sha256()
        total = 0
        while True:
            chunk = os.read(fd, min(1024 * 1024, info.st_size - total + 1))
            if not chunk:
                break
            total += len(chunk)
            _require(total <= info.st_size and total <= 256 * 1024 * 1024)
            digest.update(chunk)
        after = os.fstat(fd)
        _require(total == info.st_size and all(getattr(info, name) == getattr(after, name) for name in
                 ('st_dev', 'st_ino', 'st_mode', 'st_size', 'st_mtime_ns', 'st_ctime_ns')))
        return digest.hexdigest()
    finally:
        os.close(fd)


def _check_runtime(policy):
    _require(re.fullmatch(r'[0-9a-f]{64}', policy.gh_sha256 or '') is not None
             and re.fullmatch(r'[0-9a-f]{64}', policy.gh_config_sha256 or '') is not None
             and re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', policy.gh_version or '') is not None)
    _require(_sha_file(policy.gh_path, executable=True) == policy.gh_sha256)
    root = policy.gh_config_dir
    _require(isinstance(root, str) and _no_controls(root) and os.path.isabs(root) and os.path.realpath(root) == root)
    info = os.stat(root, follow_symlinks=False)
    _require(stat.S_ISDIR(info.st_mode) and not info.st_mode & 0o022
             and set(os.listdir(root)) == {'config.yml'})
    _require(_sha_file(os.path.join(root, 'config.yml')) == policy.gh_config_sha256)
    _require(isinstance(policy.temp_root, str) and os.path.isabs(policy.temp_root)
             and _no_controls(policy.temp_root)
             and os.path.realpath(policy.temp_root) == policy.temp_root
             and stat.S_ISDIR(os.stat(policy.temp_root, follow_symlinks=False).st_mode))


def _unique(pairs):
    output = {}
    for key, value in pairs:
        if key in output:
            raise ValueError('duplicate key')
        output[key] = value
    return output


def _no_controls(value):
    if isinstance(value, str):
        return all(ord(c) >= 32 and not 127 <= ord(c) <= 159 for c in value)
    if type(value) is list:
        return all(_no_controls(item) for item in value)
    if type(value) is dict:
        return all(_no_controls(k) and _no_controls(v) for k, v in value.items())
    return value is None or type(value) in (int, float, bool)


def _execute(argv, *, env, cwd):
    """Bound time and bytes while draining both pipes without shell execution."""
    process = subprocess.Popen(argv, env=env, cwd=cwd, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    limits = {'out': 8 * 1024 * 1024, 'err': 1024 * 1024}
    buffers = {'out': bytearray(), 'err': bytearray()}
    deadline = time.monotonic() + 120
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ, 'out')
            selector.register(process.stderr, selectors.EVENT_READ, 'err')
            while selector.get_map():
                remaining = deadline - time.monotonic()
                _require(remaining > 0)
                ready = selector.select(remaining)
                _require(bool(ready))
                for key, _events in ready:
                    chunk = os.read(key.fileobj.fileno(), 65536)
                    if not chunk:
                        selector.unregister(key.fileobj)
                    else:
                        buffers[key.data].extend(chunk)
                        _require(len(buffers[key.data]) <= limits[key.data])
            remaining = deadline - time.monotonic()
            _require(remaining > 0 and process.wait(timeout=remaining) == 0)
        return bytes(buffers['out']), bytes(buffers['err'])
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
        process.stdout.close()
        process.stderr.close()


def _statement(raw, policy, inventory):
    _require(type(raw) is bytes and 0 < len(raw) <= 8 * 1024 * 1024)
    _require(all(c >= 32 or c in (9, 10, 13) for c in raw) and 127 not in raw)
    parsed = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique,
                        parse_constant=lambda _x: (_ for _ in ()).throw(ValueError('constant')))
    _require(type(parsed) is dict and set(parsed) == {'attestation', 'verificationResult'}
             and type(parsed['attestation']) is dict and parsed['attestation']
             and type(parsed['verificationResult']) is dict)
    result = parsed['verificationResult']
    _require(result.get('mediaType') == 'application/vnd.dev.sigstore.verificationresult+json;version=0.1'
             and type(result.get('signature')) is dict and type(result['signature'].get('certificate')) is dict
             and result['signature']['certificate'] and type(result.get('verifiedTimestamps')) is list
             and result['verifiedTimestamps'])
    statement = result.get('statement')
    _require(type(statement) is dict and _no_controls(statement)
             and set(statement) == {'_type', 'subject', 'predicateType', 'predicate'}
             and statement['_type'] == 'https://in-toto.io/Statement/v1'
             and statement['predicateType'] == 'https://in-toto.io/attestation/release/v0.2')
    predicate = statement['predicate']
    _require(type(predicate) is dict and set(predicate) == {
        'databaseId', 'ownerId', 'packageId', 'purl', 'repository', 'repositoryId', 'tag'}
        and predicate['ownerId'] == str(policy.owner_id)
        and predicate['packageId'] == str(policy.package_id)
        and predicate['repositoryId'] == str(policy.repository_id)
        and predicate['databaseId'] == str(policy.release_id) and predicate['tag'] == policy.tag
        and isinstance(predicate['repository'], str)
        and predicate['repository'].lower() == (policy.owner + '/' + policy.repo).lower())
    purl = predicate['purl']
    _require(isinstance(purl, str) and purl.rsplit('@', 1)[-1] == policy.tag
             and purl.rsplit('@', 1)[0].lower() == ('pkg:github/' + policy.owner + '/' + policy.repo).lower())
    subjects = statement['subject']
    _require(type(subjects) is list and len(subjects) == len(inventory) + 1)
    tags = [item for item in subjects if type(item) is dict and 'uri' in item]
    _require(len(tags) == 1 and tags[0] == {'uri': purl, 'digest': {'sha1': policy.tag_object_sha}})
    assets = [item for item in subjects if type(item) is dict and 'name' in item]
    expected = {item['name']: item['sha256'] for item in inventory}
    _require(len(assets) == len(expected))
    actual = {}
    for item in assets:
        _require(set(item) == {'name', 'digest'} and isinstance(item['name'], str)
                 and item['name'] not in actual and type(item['digest']) is dict
                 and set(item['digest']) == {'sha256'})
        actual[item['name']] = item['digest']['sha256']
    _require(actual == expected)
    return statement


def _readback(client, policy, pair, squash):
    _require(client.path == '/repos/' + policy.owner + '/' + policy.repo
             and client.repository_id == policy.repository_id)
    repository = client.repository()
    _require(type(repository) is dict and repository.get('id') == policy.repository_id
             and type(repository.get('id')) is int and type(repository.get('owner')) is dict
             and type(repository['owner'].get('id')) is int and repository['owner']['id'] == policy.owner_id
             and isinstance(repository.get('full_name'), str)
             and repository['full_name'].lower() == (policy.owner + '/' + policy.repo).lower())
    identity = {
        'repository_id': policy.repository_id, 'version': policy.tag, 'pull_request': squash['pull_request'],
        'final_head_sha': pair.final_head_sha, 'squash_sha': pair.squash_sha,
        'inventory_digest': pair.inventory_digest, 'release_notes_digest': pair.release_notes_digest,
    }
    message = 'repo-init-stable/v1\n' + github_publisher._canonical(identity).decode('ascii')
    github_publisher._tag(client, policy.tag, pair.squash_sha, message,
                          {'name': policy.tagger_name, 'email': policy.tagger_email, 'date': policy.tagger_date},
                          policy.tag_object_sha)
    release = client.release(policy.release_id)
    _require(type(release) is dict and type(release.get('id')) is int and release['id'] == policy.release_id
             and release.get('tag_name') == policy.tag and release.get('name') == policy.tag
             and release.get('draft') is False and release.get('prerelease') is False
             and release.get('immutable') is True and type(release.get('body')) is str
             and 'sha256:' + hashlib.sha256(release['body'].encode('utf-8')).hexdigest() == pair.release_notes_digest)
    _require(github_publisher._assets(client.assets(policy.release_id), squash['asset_inventory'])
             == {name for name, _ in pair.assets})


def verify_release(policy, client, pair, release_id, *, token):
    """Verify one release and each exact staged file; return literal True only on success.

    The caller must independently authenticate the pair, authorize its use and
    pin the immutable tag-object SHA and release ID. No callable default or
    deserialized VerifiedPair is evidence that those controls succeeded.
    """
    try:
        _require(isinstance(policy, VerificationPolicy) and isinstance(pair, release_pair.VerifiedPair)
                 and type(release_id) is int and release_id == policy.release_id
                 and type(policy.owner_id) is int and 0 < policy.owner_id <= receipt.MAX_ID
                 and type(policy.repository_id) is int and 0 < policy.repository_id <= receipt.MAX_ID
                 and type(policy.package_id) is int and 0 < policy.package_id <= receipt.MAX_ID
                 and type(policy.release_id) is int and 0 < policy.release_id <= receipt.MAX_ID
                 and receipt._match(receipt._VERSION, policy.tag) and len(policy.tag) <= 64
                 and receipt._match(receipt._HEX40, policy.tag_object_sha)
                 and isinstance(policy.owner, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]{0,38}', policy.owner)
                 and isinstance(policy.repo, str) and re.fullmatch(r'[A-Za-z0-9_.-]{1,100}', policy.repo)
                 and policy.repo not in ('.', '..') and isinstance(token, str) and bool(token)
                 and all(isinstance(v, str) and 0 < len(v) <= 255 and _no_controls(v)
                         for v in (policy.tagger_name, policy.tagger_email, policy.tagger_date))
                 and len(token) <= 4096 and all(32 < ord(c) < 127 for c in token))
        squash = receipt.parse_receipt(pair.squash_receipt)
        candidate = receipt.parse_receipt(pair.candidate_receipt)
        _require(candidate['mode'] == 'candidate' and squash['mode'] == 'squash'
                 and squash['repository_id'] == policy.repository_id and candidate['repository_id'] == policy.repository_id
                 and squash['release_version'] == policy.tag and candidate['release_version'] == policy.tag
                 and squash['final_head_sha'] == candidate['source_sha'] == pair.final_head_sha
                 and squash['source_sha'] == pair.squash_sha
                 and squash['inventory_digest'] == pair.inventory_digest
                 and candidate['release_notes_digest'] == squash['release_notes_digest'] == pair.release_notes_digest
                 and type(pair.assets) is tuple and pair.assets == tuple(sorted(pair.assets)))
        inventory = squash['asset_inventory']
        _require(len(pair.assets) == len(inventory))
        for (name, data), item in zip(pair.assets, inventory):
            _require(name == item['name'] and type(data) is bytes and len(data) == item['size']
                     and hashlib.sha256(data).hexdigest() == item['sha256'])
        _check_runtime(policy)
        _readback(client, policy, pair, squash)
        with tempfile.TemporaryDirectory(prefix='repo-init-release-verify-', dir=policy.temp_root) as temp:
            env = {'GH_TOKEN': token, 'GH_HOST': 'github.com', 'GH_CONFIG_DIR': policy.gh_config_dir,
                   'GH_PROMPT_DISABLED': '1', 'GH_NO_UPDATE_NOTIFIER': '1', 'NO_COLOR': '1',
                   'XDG_CACHE_HOME': temp}
            def run(args):
                _check_runtime(policy)
                stdout, stderr = _execute([policy.gh_path, *args], env=env, cwd=temp)
                _require(type(stdout) is bytes and len(stdout) <= 8 * 1024 * 1024
                         and type(stderr) is bytes and len(stderr) <= 1024 * 1024
                         and all(c >= 32 or c in (9, 10, 13) for c in stderr) and 127 not in stderr)
                _check_runtime(policy)
                return stdout
            version = run(['--version'])
            expected_version = (r'gh version ' + re.escape(policy.gh_version)
                                + r' \([0-9]{4}-[0-9]{2}-[0-9]{2}\)\n'
                                + r'https://github\.com/cli/cli/releases/tag/v'
                                + re.escape(policy.gh_version) + r'\n?')
            _require(re.fullmatch(expected_version, version.decode('ascii')) is not None)
            repository = 'github.com/' + policy.owner + '/' + policy.repo
            baseline = _statement(run(['release', 'verify', policy.tag, '--repo', repository,
                                       '--format', 'json']), policy, inventory)
            for name, data in pair.assets:
                path = os.path.join(temp, name)
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o600)
                with os.fdopen(fd, 'wb') as stream:
                    stream.write(data)
                _require(_sha_file(path) == hashlib.sha256(data).hexdigest())
                got = _statement(run(['release', 'verify-asset', policy.tag, path, '--repo', repository,
                                      '--format', 'json']), policy, inventory)
                _require(got == baseline and _sha_file(path) == hashlib.sha256(data).hexdigest())
            _readback(client, policy, pair, squash)
        return True
    except Exception:
        raise VerificationError('Release attestation or readback is not verified') from None


def publication_verifier(policy, client, *, token, tag_witness, release_witness):
    """Bind the callback to independently frozen tag and server release ID.

    The policy may leave the two server-created IDs unset until a qualified
    witness supplies them. A callback's supplied ID never establishes that pin.
    Both witnesses and their administrative isolation must be independently
    qualified; fake in-memory witnesses are only test doubles.
    """
    _require(isinstance(policy, VerificationPolicy)
             and callable(getattr(tag_witness, 'read', None))
             and callable(getattr(release_witness, 'read', None)))

    def snapshot_tag(value):
        _require(type(value) is dict and set(value) == {'sha', 'message', 'phase'}
                 and all(type(value[key]) is str for key in value)
                 and value['phase'] == 'sealed' and receipt._match(receipt._HEX40, value['sha']))
        return dict(value)

    def snapshot_release(value):
        _require(type(value) is dict and set(value) == {'release_id', 'tag_object_sha', 'tag_message'}
                 and type(value['release_id']) is int and 0 < value['release_id'] <= receipt.MAX_ID
                 and type(value['tag_object_sha']) is str and type(value['tag_message']) is str)
        return dict(value)

    def verify(pair, release_id):
        try:
            _require(isinstance(pair, release_pair.VerifiedPair)
                     and type(policy.repository_id) is int and policy.repository_id > 0
                     and receipt._match(receipt._VERSION, policy.tag) and len(policy.tag) <= 64)
            key = str(policy.repository_id) + ':' + policy.tag
            tag = snapshot_tag(tag_witness.read(key))
            release = snapshot_release(release_witness.read(key))
            _require(release['tag_object_sha'] == tag['sha'] and release['tag_message'] == tag['message']
                     and type(release_id) is int and release_id == release['release_id']
                     and (policy.release_id is None or (type(policy.release_id) is int
                                                        and policy.release_id == release['release_id']))
                     and (policy.tag_object_sha is None or policy.tag_object_sha == tag['sha']))
            pinned = dataclass_replace(policy, release_id=release['release_id'], tag_object_sha=tag['sha'])
            _require(verify_release(pinned, client, pair, release_id, token=token) is True)
            _require(snapshot_tag(tag_witness.read(key)) == tag
                     and snapshot_release(release_witness.read(key)) == release)
            return True
        except Exception:
            raise VerificationError('Release witness or readback is not verified') from None
    return verify
