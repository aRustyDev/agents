import base64
import json
import sys
import unittest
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

    def test_full_page_without_link_is_probed(self):
        seen = []
        def get(path, params):
            seen.append(int(params['page']))
            return ([1] * 100 if params['page'] == '1' else []), None
        self.reader._get = get
        self.assertEqual(len(self.reader._pages('/keys')), 100)
        self.assertEqual(seen, [1, 2])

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
