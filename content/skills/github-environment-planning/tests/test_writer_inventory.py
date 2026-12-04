import dataclasses
import hashlib
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / 'assets/release-protection'))
import writer_inventory as inventory


class Reader:
    def __init__(self):
        self.owner = 5
        self.repo = {'id': 101, 'owner': {'id': 5, 'type': 'User'}, 'default_branch': 'main'}
        self.sha = 'a' * 40
        self.collab = (inventory.Collaborator(5, True, True, True, True, True),)
        self.keys = (inventory.DeployKey(8, True),)
        self.pending = ()
        self.flows = ((7, '.github/workflows/release.yml', 'active'),)
        self.body = b'workflow bytes'
    def actor_id(self): return self.owner
    def repository(self): return self.repo
    def default_head(self, branch): return self.sha
    def collaborators(self): return inventory.Listing(self.collab, True)
    def deploy_keys(self): return inventory.Listing(self.keys, True)
    def invitations(self): return inventory.Listing(self.pending, True)
    def workflows(self): return inventory.Listing(self.flows, True)
    def workflow_bytes(self, path, sha): return self.body


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.r = Reader()
        self.manifest = inventory.Manifest(101, 5, 'main', self.r.collab, self.r.keys,
            (inventory.Workflow(7, '.github/workflows/release.yml', 'active', hashlib.sha256(self.r.body).hexdigest()),))
    def observe(self): return inventory.observe(self.manifest, self.r)
    def test_match_retains_unconditional_unknown_coverage(self):
        result = self.observe()
        self.assertEqual(result.status, 'observed_match')
        self.assertEqual(result.unknown, inventory.UNKNOWN)
        self.assertIn('installed_apps', result.unknown)
        self.assertIn('concurrent_changes', result.unknown)
        for field in ('branch_and_ruleset_protections', 'environment_protections',
                      'repository_and_organization_variables', 'pull_request_reviews_and_release_evidence'):
            self.assertIn(field, result.unknown)
        self.assertNotIn('101', repr(result))
        self.assertNotIn('release.yml', repr(result))

    def test_actor_identity_repo_transfer_and_malformed_data(self):
        self.r.owner = 6
        self.assertEqual(self.observe().status, 'unavailable')
        self.r.owner = 5
        self.r.repo = {**self.r.repo, 'id': 102}
        self.assertEqual(self.observe().status, 'drift')
        self.r.repo = {**self.r.repo, 'id': 101, 'owner': {'id': 5, 'type': 'Organization'}}
        self.assertEqual(self.observe().status, 'unavailable')
        self.r.repo = {**self.r.repo, 'owner': {'id': 5, 'type': 'User'}}
        self.r.sha = 'invalid'
        self.assertEqual(self.observe().status, 'unavailable')

    def test_owner_must_be_visible_and_have_admin_push_and_pull(self):
        for collaborators in ((), (inventory.Collaborator(6, True, True, True, True, True),),
                              (inventory.Collaborator(5, False, True, True, True, True),),
                              (inventory.Collaborator(5, True, True, False, True, True),),
                              (inventory.Collaborator(5, True, True, True, True, False),)):
            with self.subTest():
                self.r.collab = collaborators
                self.assertEqual(self.observe().status, 'unavailable')
                bad_manifest = dataclasses.replace(self.manifest, collaborators=collaborators)
                self.assertEqual(inventory.observe(bad_manifest, self.r).status, 'unavailable')

    def test_observed_principal_workflow_and_invitation_drift(self):
        for attr, value in [('collab', self.r.collab + (inventory.Collaborator(6, False, False, True, False, True),)),
                            ('keys', self.r.keys + (inventory.DeployKey(9, False),)),
                            ('keys', (inventory.DeployKey(8, False),)), ('pending', (12,)),
                            ('flows', ((7, '.github/workflows/release.yml', 'disabled_manually'),)),
                            ('body', b'mutated workflow bytes')]:
            with self.subTest(attr=attr):
                old = getattr(self.r, attr)
                setattr(self.r, attr, value)
                self.assertEqual(self.observe().status, 'drift')
                setattr(self.r, attr, old)

    def test_incomplete_duplicate_dynamic_and_unknown_fields_are_unavailable(self):
        self.r.collaborators = lambda: inventory.Listing(self.r.collab, False)
        self.assertEqual(self.observe().status, 'unavailable')
        del self.r.collaborators
        self.r.collab += self.r.collab
        self.assertEqual(self.observe().status, 'unavailable')
        self.r.collab = self.manifest.collaborators
        self.r.keys = (inventory.DeployKey(8, None),)
        self.assertEqual(self.observe().status, 'unavailable')
        self.r.keys = self.manifest.deploy_keys
        self.r.flows = ((9, 'dynamic/dependabot/dependabot-updates', 'active'),)
        self.assertEqual(self.observe().status, 'unavailable')
        self.r.flows = ((7, '.github/workflows/release.yml', 'active'),) * 2
        self.assertEqual(self.observe().status, 'unavailable')

    def test_each_incomplete_list_is_unavailable_and_coverage_remains_unknown(self):
        for method, values in (('collaborators', self.r.collab), ('deploy_keys', self.r.keys),
                               ('invitations', self.r.pending), ('workflows', self.r.flows)):
            with self.subTest(method=method):
                setattr(self.r, method, lambda values=values: inventory.Listing(values, False))
                result = self.observe()
                self.assertEqual(result.status, 'unavailable')
                self.assertEqual(result.unknown, inventory.UNKNOWN)
                delattr(self.r, method)

    def test_head_movement_and_reader_failure_never_pass(self):
        values = iter(('a' * 40, 'b' * 40))
        self.r.default_head = lambda branch: next(values)
        self.assertEqual(self.observe().status, 'unavailable')
        self.r.default_head = lambda branch: (_ for _ in ()).throw(OSError('secret-like error'))
        self.assertEqual(self.observe().status, 'unavailable')
        self.assertNotIn('secret-like', repr(self.observe()))

    def test_invalid_manifest_is_unavailable(self):
        for manifest in (dataclasses.replace(self.manifest, owner_id=True),
                         dataclasses.replace(self.manifest, workflows=(inventory.Workflow(7, '../bad', 'active', 'a' * 64),)),
                         dataclasses.replace(self.manifest, collaborators=self.manifest.collaborators * 2),
                         dataclasses.replace(self.manifest, workflows=(inventory.Workflow(7, '.github/workflows/release.yml', 'active', 'x'),))):
            with self.subTest():
                self.assertEqual(inventory.observe(manifest, self.r).status, 'unavailable')


if __name__ == '__main__':
    unittest.main()
