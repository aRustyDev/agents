"""GitHub publisher building blocks; caller must independently enforce trust.

No lock, GitHub protection, receipt, serving-target or release attestation
verification is provided here. Unknown writes halt and require reconciliation.
"""
from dataclasses import dataclass
import json
import re
import time
from urllib import error, parse, request

import receipt


class PublishError(RuntimeError):
    pass


class WriteUncertain(PublishError):
    """A GitHub write may have taken effect; do not automatically retry it."""


@dataclass(frozen=True)
class AttestationWait:
    """Bound polls and between-operation elapsed time, never prove absence.

    Blocking GitHub reads and host controls cannot be interrupted by this
    budget. Each GitHub socket has its own timeout; neither is a hard wall clock.
    """
    max_polls: int
    interval_seconds: int
    max_seconds: int

    def __post_init__(self):
        _require(type(self.max_polls) is int and 1 <= self.max_polls <= 12
                 and type(self.interval_seconds) is int and 1 <= self.interval_seconds <= 30
                 and type(self.max_seconds) is int and 1 <= self.max_seconds <= 300,
                 'Invalid attestation wait budget')


class _NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _require(ok, message):
    if not ok:
        raise PublishError(message)


def _control(callback, *args):
    """Do not expose exception details from externally supplied controls."""
    uncertain = False
    try:
        return callback(*args)
    except WriteUncertain:
        uncertain = True
    except Exception:
        pass
    # Raising outside this handler avoids retaining the callback exception.
    # An unrelated ambient exception can still be the implicit context.
    if uncertain:
        raise WriteUncertain('Publication control outcome is uncertain') from None
    raise PublishError('Publication control failed') from None


def _control_method(obj, name, *args):
    return _control(lambda: getattr(obj, name)(*args))


class _ControlGuard:
    """Run guard cleanup without permitting it to suppress failures."""
    def __init__(self, manager):
        self.manager = manager

    def __enter__(self):
        return _control_method(self.manager, '__enter__')

    def __exit__(self, exc_type, exc, tb):
        try:
            result = _control_method(self.manager, '__exit__', exc_type, exc, tb)
        except WriteUncertain:
            raise
        except Exception:
            if not isinstance(exc, WriteUncertain):
                raise
            # A cleanup error cannot downgrade an already uncertain write.
            raise WriteUncertain('Publication write outcome is uncertain') from None
        return False if exc_type is not None else result


def _pair_material(value):
    return (value.candidate_receipt, value.squash_receipt, tuple(value.assets),
            value.inventory_digest, value.release_notes_digest,
            value.final_head_sha, value.squash_sha)


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate key')
        result[key] = value
    return result


class GitHubReleaseClient:
    """Fixed GitHub.com API and upload hosts; never follow returned URLs."""
    def __init__(self, owner, repo, token, *, repository_id):
        _require(isinstance(owner, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]{0,38}', owner),
                 'Invalid owner')
        _require(isinstance(repo, str) and re.fullmatch(r'[A-Za-z0-9_.-]{1,100}', repo)
                 and repo not in ('.', '..'), 'Invalid repository')
        _require(isinstance(token, str) and bool(token) and len(token) <= 4096
                 and all(32 < ord(c) < 127 for c in token), 'Invalid token')
        _require(type(repository_id) is int and 0 < repository_id <= receipt.MAX_ID,
                 'Reviewed repository ID required')
        self.path = '/repos/' + owner + '/' + repo
        self.repository_id = repository_id
        self._token = token
        # urllib otherwise honors ambient HTTP(S)_PROXY settings, which could
        # redirect bearer-bearing GitHub requests to an unreviewed intermediary.
        self._opener = request.build_opener(request.ProxyHandler({}), _NoRedirect())

    def _call(self, method, path, *, payload=None, raw=None, missing=False, upload=False, with_headers=False,
              expected_status=None, fresh=False, strict_links=False):
        origin = 'https://uploads.github.com' if upload else 'https://api.github.com'
        headers = {'Authorization': 'Bearer ' + self._token,
                   'Accept': 'application/vnd.github+json',
                   'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'repo-init-stable-publisher'}
        if fresh:
            headers['Cache-Control'] = 'no-cache'
        if raw is not None:
            data = raw
            headers['Content-Type'] = 'application/octet-stream'
        elif payload is not None:
            data = json.dumps(payload, ensure_ascii=True, separators=(',', ':')).encode('ascii')
            headers['Content-Type'] = 'application/json'
        else:
            data = None
        req = request.Request(origin + self.path + path, data=data, headers=headers, method=method)
        try:
            with self._opener.open(req, timeout=30) as response:
                body = response.read(8 * 1024 * 1024 + 1)
                link = response.headers.get('Link') if with_headers else None
                if strict_links:
                    links = response.headers.get_all('Link') or []
                    if type(links) is not list or len(links) > 1 or any(type(value) is not str for value in links):
                        raise ValueError('ambiguous Link headers')
                    link = links[0] if links else None
                if (len(body) > 8 * 1024 * 1024 or not 200 <= response.status < 300
                        or (expected_status is not None and response.status != expected_status)):
                    raise ValueError('invalid response')
        except error.HTTPError as exc:
            if method == 'GET' and missing and exc.code == 404:
                exc.close()
                return None
            exc.close()
            if method != 'GET':
                raise WriteUncertain('GitHub write failed or outcome is ambiguous') from None
            raise PublishError('GitHub read failed') from None
        except Exception:
            if method != 'GET':
                raise WriteUncertain('GitHub write outcome is ambiguous') from None
            raise PublishError('GitHub read failed') from None
        try:
            data = json.loads(body.decode('utf-8'), object_pairs_hook=_unique)
            return (data, link) if with_headers else data
        except (ValueError, UnicodeError, RecursionError):
            if method != 'GET':
                raise WriteUncertain('GitHub write response is invalid') from None
            raise PublishError('GitHub read response is invalid') from None

    def repository(self):
        data = self._call('GET', '')
        _require(type(data) is dict and type(data.get('id')) is int and data['id'] == self.repository_id,
                 'GitHub repository ID mismatch')
        return data

    def ref(self, tag):
        _require(receipt._match(receipt._VERSION, tag) and len(tag) <= 64, 'Invalid stable tag')
        return self._call('GET', '/git/ref/tags/' + tag, missing=True)

    def tag_object(self, sha):
        _require(isinstance(sha, str) and re.fullmatch(r'[0-9a-f]{40}', sha), 'Invalid tag object ID')
        return self._call('GET', '/git/tags/' + sha)

    def create_tag_object(self, tag, source, message, tagger):
        _require(receipt._match(receipt._VERSION, tag) and len(tag) <= 64
                 and receipt._match(receipt._HEX40, source), 'Invalid stable tag identity')
        return self._call('POST', '/git/tags', payload={
            'tag': tag, 'message': message, 'object': source, 'type': 'commit', 'tagger': tagger})

    def create_tag_ref(self, tag, sha):
        _require(receipt._match(receipt._VERSION, tag) and len(tag) <= 64
                 and receipt._match(receipt._HEX40, sha), 'Invalid stable tag identity')
        return self._call('POST', '/git/refs', payload={'ref': 'refs/tags/' + tag, 'sha': sha})

    def _next_page(self, path, page, link, *, terminal_probe=False):
        if link is None:
            return False
        _require(isinstance(link, str) and len(link) <= 8192, 'Invalid pagination header')
        seen, numbers = set(), {}
        for section in link.split(','):
            matched = re.fullmatch(r'\s*<([^<>]+)>;\s*rel="(next|prev|first|last)"\s*', section)
            _require(matched is not None, 'Invalid pagination link')
            url, rel = matched.groups()
            _require(rel not in seen, 'Duplicate pagination relation')
            seen.add(rel)
            parsed = parse.urlsplit(url)
            _require(parsed.scheme == 'https' and parsed.netloc == 'api.github.com'
                     and parsed.path in (self.path + path, '/repositories/' + str(self.repository_id) + path)
                     and not parsed.fragment,
                     'Unexpected pagination origin or path')
            try:
                params = parse.parse_qsl(parsed.query, keep_blank_values=True, strict_parsing=True)
            except ValueError:
                raise PublishError('Invalid pagination query') from None
            _require(len(params) == 2 and {key for key, _ in params} == {'per_page', 'page'},
                     'Ambiguous pagination query')
            values = dict(params)
            _require(values['per_page'] == '100' and re.fullmatch(r'[1-9][0-9]*', values['page'])
                     and int(values['page']) <= 20, 'Invalid pagination boundary')
            numbers[rel] = int(values['page'])
            expected = {'next': page + 1, 'prev': page - 1, 'first': 1}
            if rel in expected:
                _require(int(values['page']) == expected[rel], 'Inconsistent pagination link')
        if 'last' in numbers:
            if terminal_probe:
                _require(numbers['last'] == page - 1, 'Inconsistent final page')
            elif 'next' in numbers:
                _require(numbers['last'] >= page + 1, 'Inconsistent final page')
            else:
                _require(numbers['last'] == page, 'Final page contradicts missing next link')
        return 'next' in seen

    def _pages(self, path):
        items, ids = [], set()
        terminal_probe = False
        for page in range(1, 21):
            batch, link = self._call('GET', path + '?per_page=100&page=' + str(page), with_headers=True)
            _require(type(batch) is list and len(batch) <= 100, 'Invalid GitHub listing')
            has_next = self._next_page(path, page, link, terminal_probe=terminal_probe)
            if terminal_probe:
                _require(not batch and not has_next, 'Pagination was incomplete or inconsistent')
                return items
            for item in batch:
                _require(type(item) is dict and type(item.get('id')) is int and 0 < item['id'] <= receipt.MAX_ID
                         and item['id'] not in ids, 'Invalid or repeated listed ID')
                ids.add(item['id'])
            items.extend(batch)
            if not batch:
                _require(not has_next, 'Empty page has a next link')
                return items
            if not has_next:
                terminal_probe = True
        raise PublishError('GitHub listing exceeds reviewed limit')

    def releases(self):
        return self._pages('/releases')

    def release(self, release_id):
        _require(type(release_id) is int and 0 < release_id <= receipt.MAX_ID, 'Invalid release ID')
        return self._call('GET', '/releases/' + str(release_id))

    def assets(self, release_id):
        _require(type(release_id) is int and 0 < release_id <= receipt.MAX_ID, 'Invalid release ID')
        return self._pages('/releases/' + str(release_id) + '/assets')

    def release_attestation_visible(self, tag_object_sha):
        """Observe release attestations for the exact frozen tag object.

        Empty means only that this credential currently sees none; it is not
        proof of absence. A nonempty response is not verification. The SHA-1
        endpoint follows the pinned GitHub CLI and needs live private/delayed
        qualification before production use.
        """
        _require(type(tag_object_sha) is str and receipt._match(receipt._HEX40, tag_object_sha),
                 'Invalid attestation subject')
        path = '/attestations/sha1:' + tag_object_sha
        def read(page):
            value, link = self._call('GET', path + '?per_page=100&predicate_type=release&page=' + str(page),
                                     with_headers=True, expected_status=200, fresh=True, strict_links=True)
            _require(type(value) is dict and set(value) == {'attestations'}
                     and type(value['attestations']) is list and len(value['attestations']) <= 100
                     and all(type(item) is dict for item in value['attestations']),
                     'Invalid attestation listing')
            return value['attestations'], link
        first, link = read(1)
        if first:
            return True  # The independent cryptographic verifier remains mandatory.
        deprecation = '<https://docs.github.com/en/rest/about-the-rest-api/api-versions>; rel="deprecation"; type="text/html"'
        _require(link is None or link == deprecation, 'Ambiguous empty attestation listing')
        second, second_link = read(2)
        _require(not second and (second_link is None or second_link == deprecation),
                 'Ambiguous empty attestation pagination')
        return False

    def create_draft(self, tag, notes):
        _require(receipt._match(receipt._VERSION, tag) and len(tag) <= 64 and type(notes) is str,
                 'Invalid stable draft identity')
        return self._call('POST', '/releases', payload={
            'tag_name': tag, 'name': tag, 'body': notes, 'draft': True, 'prerelease': False})

    def upload_asset(self, release_id, name, data):
        _require(type(release_id) is int and 0 < release_id <= receipt.MAX_ID
                 and receipt._match(receipt._ASSET, name) and type(data) is bytes, 'Invalid upload')
        return self._call('POST', '/releases/' + str(release_id) + '/assets?name=' + parse.quote(name, safe=''),
                          raw=data, upload=True)

    def publish(self, release_id):
        _require(type(release_id) is int and 0 < release_id <= receipt.MAX_ID, 'Invalid release ID')
        return self._call('PATCH', '/releases/' + str(release_id), payload={'draft': False, 'prerelease': False})


def _canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(',', ':')).encode('ascii')


def _assets(observed, inventory):
    _require(type(observed) is list and len(observed) <= len(inventory), 'Unexpected assets')
    expected = {item['name']: item for item in inventory}
    seen, ids = set(), set()
    for asset in observed:
        _require(type(asset) is dict and type(asset.get('id')) is int and 0 < asset['id'] <= receipt.MAX_ID
                 and asset['id'] not in ids and isinstance(asset.get('name'), str)
                 and asset['name'] in expected and asset['name'] not in seen
                 and asset.get('state') == 'uploaded', 'Invalid release asset')
        want = expected[asset['name']]
        _require(type(asset.get('size')) is int and asset['size'] == want['size']
                 and asset.get('digest') == 'sha256:' + want['sha256'], 'Release asset differs')
        ids.add(asset['id'])
        seen.add(asset['name'])
    return seen


def _tag_object(client, sha, tag, source, message, tagger):
    _require(isinstance(sha, str) and re.fullmatch(r'[0-9a-f]{40}', sha), 'Invalid frozen tag ID')
    obj = client.tag_object(sha)
    _require(type(obj) is dict and obj.get('sha') == sha and obj.get('tag') == tag
             and obj.get('message') == message and type(obj.get('object')) is dict
             and obj['object'].get('type') == 'commit' and obj['object'].get('sha') == source
             and type(obj.get('tagger')) is dict
             and all(obj['tagger'].get(k) == v for k, v in tagger.items()),
             'Tag target, tagger, or frozen identity conflicts')


def _tag(client, tag, source, message, tagger, frozen_sha, *, missing=False):
    ref = client.ref(tag)
    if ref is None:
        _require(missing, 'Required tag missing')
        return False
    _require(type(ref) is dict and ref.get('ref') == 'refs/tags/' + tag
             and type(ref.get('object')) is dict and ref['object'].get('type') == 'tag'
             and isinstance(frozen_sha, str) and ref['object'].get('sha') == frozen_sha,
             'Tag does not match the independently frozen object')
    _tag_object(client, frozen_sha, tag, source, message, tagger)
    return True


def _release(client, tag, notes):
    releases = client.releases()
    _require(type(releases) is list and all(type(item) is dict and isinstance(item.get('tag_name'), str)
                                            for item in releases), 'Invalid release listing')
    found = [item for item in releases if item['tag_name'] == tag]
    _require(len(found) <= 1, 'Multiple releases use this tag')
    if not found:
        return None
    rid = found[0].get('id')
    _require(type(rid) is int and 0 < rid <= receipt.MAX_ID, 'Invalid release ID')
    value = client.release(rid)
    _require(type(value) is dict and type(value.get('id')) is int and value['id'] == rid and value.get('tag_name') == tag
             and value.get('name') == tag and value.get('body') == notes
             and type(value.get('draft')) is bool and value.get('prerelease') is False,
             'Release identity conflicts')
    return value


def publish_stable(client, *, candidate_receipt, squash_receipt, assets, notes,
                   pair_verifier, writer_guard, authorize, verify_publication, tagger, tag_witness,
                   release_witness, attestation_wait=None):
    """Publish only when independently qualified host controls all succeed.

    pair_verifier(candidate_bytes, squash_bytes, assets) must authenticate both
    receipts and return a VerifiedPair. writer_guard() must yield a callable
    confirming exclusive writers, durable uncertainty quarantine and drainage
    across restarts. authorize(effect, pair) must
    independently check live eligibility, protections and immutability before
    every write. verify_publication(pair, release_id) must independently verify
    the final release, attestation and bytes. tag_witness must independently
    and durably freeze {'sha', 'message', 'phase'} under the repository-ID and
    stable-tag key, enforce prepared-to-sealed transitions, reject rollback or
    changed identity, and quarantine uncertain reservations. A prepared record
    on entry requires independent reconciliation. release_witness must durably
    and independently bind the draft release ID to the frozen tag before asset
    upload and quarantine uncertainty. Unwitnessed existing drafts require
    independent reconciliation. With explicit ``attestation_wait``, the exact
    fixed-origin client polls the tag-object subject, treating only a strict
    empty response as not yet visible. It still runs the full verifier once;
    a nonempty response is not proof, and API or verification errors are not
    retried. The same release App installation token needs Attestations: read.
    Before any write, the host's authorization control must verify its effective
    grants; a post-publication 403 leaves a published release unfinished. Host
    credential scope and private/delayed API behavior must be independently
    qualified. Fake integrations do not qualify.
    """
    import hashlib
    _require(all(callable(x) for x in (pair_verifier, writer_guard, authorize, verify_publication)),
             'Qualified host controls are required')
    _require(_control(lambda: all(callable(getattr(tag_witness, name, None))
                                  for name in ('read', 'reserve', 'seal'))),
             'Independent frozen tag authority is required')
    _require(_control(lambda: all(callable(getattr(release_witness, name, None))
                                  for name in ('read', 'reserve'))),
             'Independent frozen release authority is required')
    _require(attestation_wait is None or type(attestation_wait) is AttestationWait,
             'Invalid attestation wait policy')
    _require(attestation_wait is None or type(client) is GitHubReleaseClient,
             'Fixed-origin GitHub client required')
    _require(type(candidate_receipt) is bytes and type(squash_receipt) is bytes
             and type(assets) is dict and type(notes) is str, 'Invalid inputs')
    candidate = receipt.parse_receipt(candidate_receipt)
    squash = receipt.parse_receipt(squash_receipt)
    _require(candidate['mode'] == 'candidate' and squash['mode'] == 'squash', 'Wrong receipt modes')
    for key in ('repository_id', 'pull_request', 'base_repository_id', 'head_repository_id',
                'base_ref', 'head_ref', 'final_head_sha', 'release_version', 'release_packages',
                'release_notes_digest'):
        _require(candidate[key] == squash[key], 'Receipt pair identity differs')
    _require(type(tagger) is dict and set(tagger) == {'name', 'email', 'date'}
             and all(isinstance(v, str) and 0 < len(v) <= 255 and '\n' not in v and '\r' not in v
                     for v in tagger.values()), 'Invalid reviewed tagger')
    tagger = dict(tagger)
    try:
        notes_bytes = notes.encode('utf-8')
    except UnicodeError:
        raise PublishError('Invalid release notes') from None
    _require(len(notes_bytes) <= 1024 * 1024
             and 'sha256:' + hashlib.sha256(notes_bytes).hexdigest() == squash['release_notes_digest'],
             'Release notes differ from reviewed digest')
    inventory = squash['asset_inventory']
    _require(set(assets) == {item['name'] for item in inventory}, 'Asset names differ from staged inventory')
    frozen = {}
    for item in inventory:
        data = assets[item['name']]
        _require(type(data) is bytes and len(data) <= 64 * 1024 * 1024 and len(data) == item['size']
                 and hashlib.sha256(data).hexdigest() == item['sha256'], 'Asset bytes differ from stage')
        frozen[item['name']] = data
    _require(sum(map(len, frozen.values())) <= 256 * 1024 * 1024, 'Asset set exceeds limit')
    tag, source = squash['release_version'], squash['source_sha']
    message = 'repo-init-stable/v1\n' + _canonical({
        'repository_id': squash['repository_id'], 'version': tag, 'pull_request': squash['pull_request'],
        'final_head_sha': squash['final_head_sha'], 'squash_sha': source,
        'inventory_digest': squash['inventory_digest'], 'release_notes_digest': squash['release_notes_digest'],
    }).decode('ascii')

    def check_pair():
        try:
            pair = _control(pair_verifier, candidate_receipt, squash_receipt, dict(frozen))
            _require(_control(_pair_material, pair) == (
                candidate_receipt, squash_receipt, tuple(sorted(frozen.items())),
                squash['inventory_digest'], squash['release_notes_digest'],
                squash['final_head_sha'], source), 'Receipt pair was not verified')
            return pair
        except PublishError:
            raise
        except Exception:
            raise PublishError('Receipt pair verification failed') from None

    witness_key = str(squash['repository_id']) + ':' + tag
    return _publish_guarded(client, writer_guard, authorize, verify_publication, check_pair,
                            squash, inventory, frozen, tag, source, message, tagger, notes,
                            tag_witness, release_witness, witness_key, attestation_wait)


def _publish_guarded(client, writer_guard, authorize, verify_publication, check_pair,
                     squash, inventory, frozen, tag, source, message, tagger, notes, tag_witness,
                     release_witness, witness_key, attestation_wait):
    try:
        with _ControlGuard(_control(writer_guard)) as confirm:
            _require(callable(confirm), 'Writer guard confirmation missing')
            frozen_record = None
            frozen_release = None
            tag_observed = False
            release_observed = False

            def check_witnesses():
                if tag_observed:
                    current_tag = _control_method(tag_witness, 'read', witness_key)
                    _require((current_tag is None if frozen_record is None else
                              type(current_tag) is dict and set(current_tag) == {'sha', 'message', 'phase'}
                              and all(type(current_tag[key]) is str for key in current_tag)
                              and current_tag == frozen_record),
                             'Frozen tag authority changed')
                if release_observed:
                    current_release = _control_method(release_witness, 'read', witness_key)
                    _require((current_release is None if frozen_release is None else
                              type(current_release) is dict
                              and set(current_release) == {'release_id', 'tag_object_sha', 'tag_message'}
                              and type(current_release['release_id']) is int
                              and type(current_release['tag_object_sha']) is str
                              and type(current_release['tag_message']) is str
                              and current_release == frozen_release),
                             'Frozen release authority changed')

            def check_remote(name, release_id, expected_assets):
                if not tag_observed:
                    return
                if name in ('create-tag-object', 'reserve-tag-object', 'create-tag-ref'):
                    _require(not _tag(client, tag, source, message, tagger, frozen_sha, missing=True),
                             'Tag appeared before the effect')
                else:
                    _tag(client, tag, source, message, tagger, frozen_sha)
                current_release = _release(client, tag, notes)
                if name in ('create-tag-object', 'reserve-tag-object', 'create-tag-ref',
                            'seal-tag-object', 'create-draft'):
                    _require(current_release is None, 'Release appeared before the effect')
                else:
                    _require(type(release_id) is int and current_release is not None
                             and current_release['id'] == release_id
                             and current_release['draft'] is (name != 'verify-publication'),
                             'Release changed before the effect')
                    if name == 'verify-publication':
                        _require(current_release.get('immutable') is True, 'Published release is not immutable')
                    _require(type(expected_assets) is frozenset
                             and _assets(client.assets(release_id), inventory) == expected_assets,
                             'Release inventory changed before the effect')

            def effect(name, release_id=None, expected_assets=None):
                _require(_control(confirm) is True, 'Writer exclusivity is not confirmed')
                check_witnesses()
                pair = check_pair()
                checked_pair = _control(_pair_material, pair)
                _require(_control(authorize, name, pair) is True, 'Effect authorization failed')
                _require(_control(_pair_material, pair) == checked_pair, 'Checked receipt pair changed')
                check_witnesses()
                check_remote(name, release_id, expected_assets)
                check_witnesses()
                _require(_control(confirm) is True, 'Writer exclusivity was lost')
                _require(_control(_pair_material, pair) == checked_pair, 'Checked receipt pair changed')
                return pair

            effect('read')
            repository = client.repository()
            _require(type(repository) is dict and type(repository.get('id')) is int
                     and repository['id'] == squash['repository_id'], 'GitHub repository differs')
            frozen_record = _control_method(tag_witness, 'read', witness_key)
            _require(frozen_record is None or (type(frozen_record) is dict
                     and set(frozen_record) == {'sha', 'message', 'phase'}
                     and frozen_record['message'] == message and frozen_record['phase'] in ('prepared', 'sealed')
                     and type(frozen_record['sha']) is str and type(frozen_record['message']) is str
                     and type(frozen_record['phase']) is str
                     and re.fullmatch(r'[0-9a-f]{40}', frozen_record['sha'])), 'Invalid frozen tag record')
            _require(frozen_record is None or frozen_record['phase'] == 'sealed',
                     'Prepared tag requires independent recovery')
            frozen_record = None if frozen_record is None else dict(frozen_record)
            tag_observed = True
            frozen_sha = None if frozen_record is None else frozen_record['sha']
            frozen_release = _control_method(release_witness, 'read', witness_key)
            _require(frozen_release is None or (
                type(frozen_release) is dict
                and set(frozen_release) == {'release_id', 'tag_object_sha', 'tag_message'}
                and type(frozen_release['release_id']) is int
                and 0 < frozen_release['release_id'] <= receipt.MAX_ID
                and type(frozen_release['tag_object_sha']) is str
                and type(frozen_release['tag_message']) is str
                and frozen_release['tag_object_sha'] == frozen_sha
                and frozen_release['tag_message'] == message), 'Invalid frozen release record')
            frozen_release = None if frozen_release is None else dict(frozen_release)
            release_observed = True
            has_tag = _tag(client, tag, source, message, tagger, frozen_sha, missing=True)
            _require(has_tag or frozen_record is None, 'Previously sealed tag is missing')
            current = _release(client, tag, notes)
            _require(has_tag or current is None, 'Release exists without its frozen tag')
            _require((frozen_release is None and current is None)
                     or (frozen_release is not None and current is not None
                         and frozen_release['release_id'] == current['id']),
                     'Release does not match independently frozen identity')
            if current is not None:
                _assets(client.assets(current['id']), inventory)
            if not has_tag:
                if frozen_sha is None:
                    effect('create-tag-object')
                    created = client.create_tag_object(tag, source, message, tagger)
                    _require(type(created) is dict and isinstance(created.get('sha'), str)
                             and re.fullmatch(r'[0-9a-f]{40}', created['sha']), 'Tag object response invalid')
                    frozen_sha = created['sha']
                    _tag_object(client, frozen_sha, tag, source, message, tagger)
                    effect('reserve-tag-object')
                    frozen_record = {'sha': frozen_sha, 'message': message, 'phase': 'prepared'}
                    _require(_control_method(tag_witness, 'reserve', witness_key, dict(frozen_record)) is True
                             and _control_method(tag_witness, 'read', witness_key) == frozen_record, 'Frozen tag reservation uncertain')
                else:
                    _tag_object(client, frozen_sha, tag, source, message, tagger)
                _require(client.ref(tag) is None, 'Tag appeared before ref creation')
                effect('create-tag-ref')
                _require(_control_method(tag_witness, 'read', witness_key) == frozen_record, 'Frozen tag authority changed')
                client.create_tag_ref(tag, frozen_sha)
                _tag(client, tag, source, message, tagger, frozen_sha)
                effect('seal-tag-object')
                _require(_control_method(tag_witness, 'seal', witness_key, dict(frozen_record)) is True, 'Tag seal uncertain')
                frozen_record = {'sha': frozen_sha, 'message': message, 'phase': 'sealed'}
                _require(_control_method(tag_witness, 'read', witness_key) == frozen_record, 'Tag seal not confirmed')
            _tag(client, tag, source, message, tagger, frozen_sha)
            current = _release(client, tag, notes)
            _require((frozen_release is None and current is None)
                     or (frozen_release is not None and current is not None
                         and frozen_release['release_id'] == current['id']),
                     'Release changed before draft creation')
            if current is None:
                effect('create-draft')
                client.create_draft(tag, notes)
                current = _release(client, tag, notes)
                _require(current is not None, 'Created draft is not readable')
                _require(current['draft'] is True, 'Created release is not a draft')
                _require(_control_method(release_witness, 'read', witness_key) is None, 'Release witness appeared unexpectedly')
                effect('reserve-release-id', current['id'], frozenset())
                frozen_release = {'release_id': current['id'], 'tag_object_sha': frozen_sha,
                                  'tag_message': message}
                _require(_control_method(release_witness, 'reserve', witness_key, dict(frozen_release)) is True
                         and _control_method(release_witness, 'read', witness_key) == frozen_release,
                         'Release reservation uncertain')
            rid = current['id']
            observed = _assets(client.assets(rid), inventory)
            if current['draft'] is True:
                for item in inventory:
                    if item['name'] not in observed:
                        _require(_control_method(tag_witness, 'read', witness_key) == frozen_record, 'Frozen tag authority changed')
                        _tag(client, tag, source, message, tagger, frozen_sha)
                        fresh = _release(client, tag, notes)
                        _require(fresh is not None and fresh['id'] == rid and fresh['draft'] is True,
                                 'Draft changed')
                        observed = _assets(client.assets(rid), inventory)
                        _require(item['name'] not in observed, 'Asset appeared before upload')
                        effect('upload-asset', rid, frozenset(observed))
                        client.upload_asset(rid, item['name'], frozen[item['name']])
                        observed = _assets(client.assets(rid), inventory)
                        _require(item['name'] in observed, 'Uploaded asset is not readable')
                _require(observed == set(frozen), 'Stable inventory incomplete')
                _require(_control_method(tag_witness, 'read', witness_key) == frozen_record, 'Frozen tag authority changed')
                _tag(client, tag, source, message, tagger, frozen_sha)
                fresh = _release(client, tag, notes)
                _require(fresh is not None and fresh['id'] == rid and fresh['draft'] is True,
                         'Draft changed before publication')
                _require(_assets(client.assets(rid), inventory) == set(frozen), 'Stable inventory changed')
                effect('publish', rid, frozenset(frozen))
                client.publish(rid)
                current = _release(client, tag, notes)
            _require(current is not None and current['id'] == rid and current['draft'] is False
                     and current.get('immutable') is True, 'Published release is not immutable')
            _require(_control_method(tag_witness, 'read', witness_key) == frozen_record, 'Frozen tag authority changed')
            _tag(client, tag, source, message, tagger, frozen_sha)
            _require(_assets(client.assets(rid), inventory) == set(frozen), 'Published inventory differs')
            pair = effect('verify-publication', rid, frozenset(frozen))
            if attestation_wait is not None:
                deadline = time.monotonic() + attestation_wait.max_seconds
                for poll in range(attestation_wait.max_polls):
                    _require(time.monotonic() < deadline, 'Attestation visibility wait expired')
                    visible = client.release_attestation_visible(frozen_sha)
                    # Recheck after each observation, before verification or sleeping.
                    pair = effect('verify-publication', rid, frozenset(frozen))
                    _require(time.monotonic() < deadline, 'Attestation visibility wait expired')
                    if visible is True:
                        break
                    _require(visible is False and poll + 1 < attestation_wait.max_polls,
                             'Release attestation is not yet visible')
                    _require(time.monotonic() + attestation_wait.interval_seconds < deadline,
                             'Attestation visibility wait expired')
                    time.sleep(attestation_wait.interval_seconds)
                    pair = effect('verify-publication', rid, frozenset(frozen))
                else:
                    raise PublishError('Release attestation is not yet visible')
            # Retain the verified material independently of the callback's
            # object, then sample eligibility and evidence again after the
            # potentially long external verification. This does not replace
            # the host's independent, continuously enforced writer fence.
            verified_pair = _control(_pair_material, pair)
            _require(_control(verify_publication, pair, rid) is True, 'Independent publication verification failed')
            _require(_control(_pair_material, pair) == verified_pair, 'Verified receipt pair changed')
            pair = effect('verify-publication', rid, frozenset(frozen))
            _require(_control(_pair_material, pair) == verified_pair, 'Verified receipt pair changed')
            return {'release_id': rid, 'tag': tag, 'source_sha': source,
                    'inventory_digest': squash['inventory_digest']}
    except PublishError:
        raise
    except Exception:
        raise PublishError('Writer control or publication failed') from None
