"""Bounded GitHub.com owner-visible GET adapter for writer drift observation."""
import base64
import binascii
import json
import re
from urllib import request
from urllib.parse import parse_qsl, quote, urlencode, urlsplit

import writer_inventory as inventory

MAX_JSON = 2 * 1024 * 1024
MAX_WORKFLOW = 1024 * 1024
PAGE_SIZE = 100
MAX_PAGES = 100


class InventoryReadError(Exception):
    """An authoritative, complete read is unavailable."""


def _deny():
    raise InventoryReadError('Repository observation unavailable')


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            _deny()
        result[key] = value
    return result


class _NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        _deny()


class GitHubPersonalReader:
    """Use a trusted owner user token for a pinned personal repo; GET only.

    This adapter does not enumerate installations, OAuth authorizations, PATs,
    external actors or runtime credentials, and it cannot freeze GitHub state.
    """
    def __init__(self, owner, repo, repository_id, owner_id, token, *, owner_visibility_reviewed=False):
        if (owner_visibility_reviewed is not True
                or not all(isinstance(v, str) and re.fullmatch(r'[A-Za-z0-9_.-]+', v) and v not in ('.', '..')
                    for v in (owner, repo)) or type(repository_id) is not int or repository_id < 1
                or type(owner_id) is not int or owner_id < 1
                or not isinstance(token, str) or not re.fullmatch(r'[!-~]{1,4096}', token)):
            _deny()
        self.owner = owner
        self.repo = repo
        self.repository_id = repository_id
        self.owner_id = owner_id
        self.token = token
        self.prefix = '/repos/' + quote(owner, safe='') + '/' + quote(repo, safe='')
        self.opener = request.build_opener(_NoRedirect())

    def _get(self, path, params=None):
        if not isinstance(path, str) or not path.startswith('/') or '?' in path or '#' in path:
            _deny()
        url = 'https://api.github.com' + path
        if params:
            url += '?' + urlencode(params)
        req = request.Request(url, method='GET', headers={'Accept': 'application/vnd.github+json',
                              'Authorization': 'Bearer ' + self.token,
                              'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'release-writer-inventory'})
        try:
            with self.opener.open(req, timeout=10) as response:
                data = response.read(MAX_JSON + 1)
                link = response.headers.get('Link')
                if response.status != 200 or len(data) > MAX_JSON:
                    _deny()
            parsed = json.loads(data, object_pairs_hook=_unique, parse_constant=lambda _: _deny())
            return parsed, link
        except InventoryReadError:
            raise
        except Exception as exc:
            raise InventoryReadError('Repository observation unavailable') from exc

    def _next(self, link, path, base_params, page, *, empty_page=False):
        if link is None:
            return False
        if not isinstance(link, str) or len(link) > 8192:
            _deny()
        if not path.startswith(self.prefix + '/'):
            _deny()
        # GitHub can canonicalize Link paths to numeric repository IDs. The
        # alternate may only identify this pinned repository and endpoint.
        numeric_path = '/repositories/' + str(self.repository_id) + path[len(self.prefix):]
        relations = {}
        for part in link.split(','):
            match = re.fullmatch(r'\s*<([^>]+)>;\s*rel="([a-z]+)"\s*', part)
            if not match or match.group(2) not in ('next', 'prev', 'first', 'last') or match.group(2) in relations:
                _deny()
            try:
                value = urlsplit(match.group(1))
                pairs = parse_qsl(value.query, keep_blank_values=True, strict_parsing=True)
            except ValueError:
                _deny()
            query = dict(pairs)
            if ((value.scheme, value.netloc) != ('https', 'api.github.com')
                    or value.path not in (path, numeric_path)
                    or value.fragment or len(pairs) != len(base_params) + 2
                    or len(query) != len(pairs) or query.get('per_page') != str(PAGE_SIZE)
                    or any(query.get(k) != v for k, v in base_params.items())
                    or not re.fullmatch(r'[1-9][0-9]{0,5}', query.get('page', ''))):
                _deny()
            relations[match.group(2)] = int(query['page'])
        if ('next' in relations and relations['next'] != page + 1
                or 'prev' in relations and relations['prev'] != page - 1
                or 'first' in relations and relations['first'] != 1
                or ('last' in relations and relations['last'] < page
                    and not (empty_page and page > 1 and relations['last'] == page - 1
                             and 'next' not in relations))
                or 'last' in relations and relations['last'] > page and 'next' not in relations
                or 'last' in relations and 'next' in relations and relations['next'] > relations['last']):
            _deny()
        return 'next' in relations

    def _pages(self, suffix, *, field=None, params=None):
        path = self.prefix + suffix
        base = dict(params or {})
        result = []
        expected_total = None
        terminal_probe = False
        for page in range(1, MAX_PAGES + 1):
            body, link = self._get(path, {**base, 'per_page': str(PAGE_SIZE), 'page': str(page)})
            if field is None:
                batch = body
            else:
                if not isinstance(body, dict) or type(body.get('total_count')) is not int:
                    _deny()
                total = body['total_count']
                if total < 0 or total > PAGE_SIZE * MAX_PAGES or (expected_total is not None and total != expected_total):
                    _deny()
                expected_total = total
                batch = body.get(field)
            if not isinstance(batch, list) or len(batch) > PAGE_SIZE:
                _deny()
            result.extend(batch)
            if expected_total is not None and len(result) > expected_total:
                _deny()
            next_page = self._next(link, path, base, page, empty_page=not batch and terminal_probe)
            if next_page:
                if not batch:
                    _deny()
                terminal_probe = False
                continue
            if len(batch) == PAGE_SIZE:
                # Probe the next numeric page; missing Link must not silently
                # truncate a full page.
                terminal_probe = True
                continue
            if expected_total is not None and len(result) != expected_total:
                _deny()
            return result
        _deny()

    def actor_id(self):
        user, _ = self._get('/user')
        if not isinstance(user, dict) or type(user.get('id')) is not int or user['id'] != self.owner_id:
            _deny()
        return user['id']

    def repository(self):
        data, _ = self._get(self.prefix)
        if not isinstance(data, dict) or data.get('full_name', '').lower() != f'{self.owner}/{self.repo}'.lower():
            _deny()
        return {'id': data.get('id'), 'owner': {'id': data.get('owner', {}).get('id'),
                'type': data.get('owner', {}).get('type')}, 'default_branch': data.get('default_branch')}

    def default_head(self, branch):
        if not isinstance(branch, str) or not branch or len(branch) > 255:
            _deny()
        body, _ = self._get(self.prefix + '/branches/' + quote(branch, safe=''))
        return body.get('commit', {}).get('sha') if isinstance(body, dict) else None

    def collaborators(self):
        output = []
        for item in self._pages('/collaborators', params={'affiliation': 'all'}):
            if not isinstance(item, dict) or not isinstance(item.get('permissions'), dict):
                _deny()
            p = item['permissions']
            output.append(inventory.Collaborator(item.get('id'), *(p.get(k) for k in ('admin', 'maintain', 'push', 'triage', 'pull'))))
        return inventory.Listing(tuple(output), True)

    def deploy_keys(self):
        output = []
        for item in self._pages('/keys'):
            if not isinstance(item, dict):
                _deny()
            # Never retain the API's public key, name or URL.
            output.append(inventory.DeployKey(item.get('id'), item.get('read_only')))
        return inventory.Listing(tuple(output), True)

    def invitations(self):
        output = []
        for item in self._pages('/invitations'):
            if not isinstance(item, dict):
                _deny()
            output.append(item.get('id'))
        return inventory.Listing(tuple(output), True)

    def workflows(self):
        output = []
        for item in self._pages('/actions/workflows', field='workflows'):
            if not isinstance(item, dict):
                _deny()
            output.append((item.get('id'), item.get('path'), item.get('state')))
        return inventory.Listing(tuple(output), True)

    def workflow_bytes(self, path, commit):
        if (not isinstance(path, str) or not re.fullmatch(r'\.github/workflows/[A-Za-z0-9_.-]+\.ya?ml', path)
                or not isinstance(commit, str) or not re.fullmatch(r'[0-9a-f]{40}', commit)):
            _deny()
        body, _ = self._get(self.prefix + '/contents/' + quote(path, safe='/'), {'ref': commit})
        if (not isinstance(body, dict) or body.get('type') != 'file' or body.get('path') != path
                or body.get('encoding') != 'base64' or type(body.get('size')) is not int
                or not 0 < body['size'] <= MAX_WORKFLOW or not isinstance(body.get('content'), str)):
            _deny()
        content = body['content'].replace('\n', '').replace('\r', '')
        if len(content) > ((MAX_WORKFLOW + 2) // 3) * 4:
            _deny()
        try:
            decoded = base64.b64decode(content, validate=True)
        except (ValueError, binascii.Error):
            _deny()
        if len(decoded) != body['size']:
            _deny()
        return decoded
