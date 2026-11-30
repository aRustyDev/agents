import base64
import json
import sys
import unittest
from unittest import mock
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).parents[1] / 'assets/release-protection'))
import writer_inventory_github as github


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.reader = github.GitHubPersonalReader('acme', 'repo', 101, 5, 'test-token', owner_visibility_reviewed=True)
        self.prefix = '/repos/acme/repo'

    def test_owner_visibility_is_an_explicit_trusted_requirement(self):
        with self.assertRaises(github.InventoryReadError):
            github.GitHubPersonalReader('acme', 'repo', 101, 5, 'test-token')
        with self.assertRaises(github.InventoryReadError):
            github.GitHubPersonalReader('acme', 'repo', 101, 5, 'test-token', owner_visibility_reviewed=1)

    def test_pages_follow_verified_next_and_reject_untrusted_links(self):
        seen = []
        def get(path, params):
            page = int(params['page'])
            seen.append(page)
            if page == 1:
                return [1] * 100, '<https://api.github.com/repos/acme/repo/keys?per_page=100&page=2>; rel="next"'
            return [2], None
        self.reader._get = get
        self.assertEqual(len(self.reader._pages('/keys')), 101)
        self.assertEqual(seen, [1, 2])
        for link in ('<https://attacker.invalid/repos/acme/repo/keys?per_page=100&page=2>; rel="next"',
                     '<https://api.github.com/repos/acme/repo/keys?per_page=100&page=3>; rel="next"',
                     '<https://api.github.com/repos/acme/repo/keys?per_page=100&page=2&x=1>; rel="next"',
                     '<https://attacker.invalid/repos/acme/repo/keys?per_page=100&page=2>; rel="last"',
                     '<https://api.github.com/repos/acme/repo/keys?per_page=100&page=3>; rel="last"',
                     'malformed'):
            with self.subTest(link=link):
                self.reader._get = lambda *args, **kwargs: ([1], link)
                with self.assertRaises(github.InventoryReadError): self.reader._pages('/keys')

    def test_numeric_repository_link_keeps_synthesized_original_request(self):
        seen = []
        def get(path, params):
            seen.append((path, dict(params)))
            if params['page'] == '1':
                return ({'total_count': 3, 'workflows': [1, 2]},
                        '<https://api.github.com/repositories/101/actions/workflows?per_page=2&page=2>; rel="next", '
                        '<https://api.github.com/repositories/101/actions/workflows?per_page=2&page=2>; rel="last"')
            return ({'total_count': 3, 'workflows': [3]},
                    '<https://api.github.com/repositories/101/actions/workflows?per_page=2&page=1>; rel="prev"')
        self.reader._get = get
        with mock.patch.object(github, 'PAGE_SIZE', 2):
            self.assertEqual(self.reader._pages('/actions/workflows', field='workflows'), [1, 2, 3])
        self.assertEqual(seen, [('/repos/acme/repo/actions/workflows', {'per_page': '2', 'page': '1'}),
                                ('/repos/acme/repo/actions/workflows', {'per_page': '2', 'page': '2'})])

    def test_numeric_links_reject_other_repositories_endpoints_and_origins(self):
        path = '/repos/acme/repo/actions/workflows'
        bad_paths = ('/repositories/102/actions/workflows', '/repositories/0101/actions/workflows',
                     '/repositories/101/keys', '/repositories/101/actions/workflows/extra',
                     '/repositories/101/actions%2Fworkflows', '/repos/acme/other/actions/workflows')
        for target in bad_paths:
            with self.subTest(target=target):
                link = f'<https://api.github.com{target}?per_page=100&page=2>; rel="next"'
                with self.assertRaises(github.InventoryReadError):
                    self.reader._next(link, path, {}, 1)
        for origin in ('https://attacker.invalid', 'http://api.github.com',
                       'https://api.github.com:443', 'https://api.github.com@attacker.invalid'):
            with self.subTest(origin=origin):
                link = f'<{origin}/repositories/101/actions/workflows?per_page=100&page=2>; rel="next"'
                with self.assertRaises(github.InventoryReadError):
                    self.reader._next(link, path, {}, 1)
        link = '<https://api.github.com/repositories/101/actions/workflows?per_page=100&page=2&x=1>; rel="next"'
        with self.assertRaises(github.InventoryReadError):
            self.reader._next(link, path, {}, 1)

    def test_full_page_without_link_is_probed(self):
        seen = []
        def get(path, params):
            seen.append(int(params['page']))
            return ([1] * 100 if params['page'] == '1' else []), None
        self.reader._get = get
        self.assertEqual(len(self.reader._pages('/keys')), 100)
        self.assertEqual(seen, [1, 2])

    def test_empty_probe_can_reference_immediately_previous_last_page(self):
        seen = []
        def get(path, params):
            page = int(params['page'])
            seen.append(page)
            if page == 1:
                return {'total_count': 2, 'workflows': [1, 2]}, None
            return ({'total_count': 2, 'workflows': []},
                    '<https://api.github.com/repositories/101/actions/workflows?per_page=2&page=1>; rel="prev", '
                    '<https://api.github.com/repositories/101/actions/workflows?per_page=2&page=1>; rel="last", '
                    '<https://api.github.com/repositories/101/actions/workflows?per_page=2&page=1>; rel="first"')
        self.reader._get = get
        with mock.patch.object(github, 'PAGE_SIZE', 2):
            self.assertEqual(self.reader._pages('/actions/workflows', field='workflows'), [1, 2])
        self.assertEqual(seen, [1, 2])

    def test_empty_page_after_server_next_is_not_treated_as_terminal_probe(self):
        def get(path, params):
            if params['page'] == '1':
                return [1], '<https://api.github.com/repositories/101/keys?per_page=2&page=2>; rel="next"'
            return [], '<https://api.github.com/repositories/101/keys?per_page=2&page=1>; rel="last"'
        self.reader._get = get
        with mock.patch.object(github, 'PAGE_SIZE', 2):
            with self.assertRaises(github.InventoryReadError):
                self.reader._pages('/keys')

    def test_past_last_is_allowed_only_for_one_empty_terminal_probe(self):
        path = '/repos/acme/repo/actions/workflows'
        prior = '<https://api.github.com/repositories/101/actions/workflows?per_page=100&page=1>; rel="last"'
        with self.assertRaises(github.InventoryReadError):
            self.reader._next(prior, path, {}, 2, empty_page=False)
        with self.assertRaises(github.InventoryReadError):
            self.reader._next(prior, path, {}, 3, empty_page=True)
        next_link = (prior + ', <https://api.github.com/repositories/101/actions/workflows?'
                     'per_page=100&page=3>; rel="next"')
        with self.assertRaises(github.InventoryReadError):
            self.reader._next(next_link, path, {}, 2, empty_page=True)
        self.assertFalse(self.reader._next(prior, path, {}, 2, empty_page=True))

    def test_changing_total_and_partial_workflow_pages_deny(self):
        def changing(path, params):
            if params['page'] == '1':
                return {'total_count': 101, 'workflows': [1] * 100}, None
            return {'total_count': 102, 'workflows': [2]}, None
        self.reader._get = changing
        with self.assertRaises(github.InventoryReadError): self.reader._pages('/actions/workflows', field='workflows')
        self.reader._get = lambda *args, **kwargs: ({'total_count': 2, 'workflows': [1]}, None)
        with self.assertRaises(github.InventoryReadError): self.reader._pages('/actions/workflows', field='workflows')

    def test_repo_and_owner_are_pinned_and_sensitive_key_fields_are_dropped(self):
        response = {'id': 101, 'full_name': 'acme/repo', 'owner': {'id': 5, 'type': 'User'}, 'default_branch': 'main'}
        self.reader._get = lambda path, params=None: (response, None)
        self.assertEqual(self.reader.repository()['id'], 101)
        self.reader._get = lambda path, params=None: ({'id': 6}, None)
        with self.assertRaises(github.InventoryReadError): self.reader.actor_id()
        self.reader._pages = lambda *args, **kwargs: [{'id': 8, 'read_only': True, 'key': 'do-not-retain', 'title': 'private'}]
        keys = self.reader.deploy_keys()
        self.assertEqual(len(keys.items), 1)
        self.assertNotIn('do-not-retain', repr(keys))
        self.assertNotIn('private', repr(keys))

    def test_workflow_content_is_bounded_immutable_and_complete(self):
        path = '.github/workflows/release.yml'
        raw = b'test workflow'
        self.reader._get = lambda *args, **kwargs: ({'type': 'file', 'path': path, 'size': len(raw),
                      'encoding': 'base64', 'content': base64.b64encode(raw).decode()}, None)
        self.assertEqual(self.reader.workflow_bytes(path, 'a' * 40), raw)
        for bad in ('../bad.yml', '.github/workflows/bad.yml?evil=1'):
            with self.assertRaises(github.InventoryReadError): self.reader.workflow_bytes(bad, 'a' * 40)
        with self.assertRaises(github.InventoryReadError): self.reader.workflow_bytes(path, 'refs/heads/main')
        self.reader._get = lambda *args, **kwargs: ({'type': 'file', 'path': path, 'size': len(raw)+1,
                      'encoding': 'base64', 'content': base64.b64encode(raw).decode()}, None)
        with self.assertRaises(github.InventoryReadError): self.reader.workflow_bytes(path, 'a' * 40)

    def test_get_accepts_only_json_and_rejects_duplicate_keys_and_redirects(self):
        class Response:
            status = 200
            headers = {}
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, limit): return b'{"id":1,"id":2}'
        self.reader.opener = SimpleNamespace(open=lambda *args, **kwargs: Response())
        with self.assertRaises(github.InventoryReadError): self.reader._get('/user')
        with self.assertRaises(github.InventoryReadError): github._NoRedirect().redirect_request(None, None, None, None, None, None)


if __name__ == '__main__':
    unittest.main()
