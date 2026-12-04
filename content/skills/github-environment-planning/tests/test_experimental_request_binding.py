from dataclasses import replace
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release-protection'))
import experimental_checkpoint as checkpoint
import experimental_checkpoint_lock as checkpoint_lock
import experimental_request_binding as binding


DOMAIN = 'a' * 64
SNAPSHOT = (b'queue', b'other')


class FakeAuthority:
    """Deterministic simulation; not an independent authority."""
    def __init__(self):
        self.record = checkpoint.Record(DOMAIN, 1, 'settled', checkpoint.snapshot_digest(SNAPSHOT))
        self.reads = self.writes = 0
    def read(self):
        self.reads += 1
        return self.record
    def compare_and_swap(self, expected, replacement):
        self.writes += 1
        if self.record != expected:
            return False
        self.record = replacement
        return True


class BindingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.authority = FakeAuthority()
        cp = checkpoint.Checkpoint(self.authority, lambda: SNAPSHOT, DOMAIN, repository_id=11)
        self.control = checkpoint_lock.SerializedCheckpoint(cp, str((Path(self.tmp.name) / 'checkpoint.lock').resolve()))
        self.repo = binding.Repository(11, 'owner', 'repo', 'release test', 'RELEASE')
        self.dispatcher = binding.BoundDispatcher(self.control, self.repo)

    def callback(self, **changes):
        return replace(checkpoint.Target('callback', 11, 'release test', 'approve', 42, 1, 66, 77), **changes)

    def variable(self, **changes):
        return replace(checkpoint.Target('repository_variable', 11, 'RELEASE', 'set_true', before='false'), **changes)

    def test_live_dispatch_is_disabled_before_journal_or_effect(self):
        with self.assertRaises(binding.BindingError):
            self.dispatcher.execute(self.callback())
        self.assertEqual((self.authority.reads, self.authority.writes), (0, 0))

    def test_callback_description_is_derived_without_sending(self):
        self.assertEqual(binding.describe(self.repo, self.callback()),
            {'method': 'POST', 'path': '/repos/owner/repo/actions/runs/42/deployment_protection_rule',
             'body': {'environment_name': 'release test', 'state': 'approved'}})
        self.assertEqual(binding.describe(self.repo, self.callback(action='reject'))['body']['state'], 'rejected')
        self.assertEqual((self.authority.reads, self.authority.writes), (0, 0))

    def test_variable_description_is_derived_without_sending(self):
        self.assertEqual(binding.describe(self.repo, self.variable()),
            {'method': 'PATCH', 'path': '/repos/owner/repo/actions/variables/RELEASE', 'body': {'value': 'true'}})
        self.assertEqual(binding.describe(self.repo, self.variable(action='set_false'))['body']['value'], 'false')

    def test_substituted_repository_environment_variable_or_job_are_denied(self):
        for target in (self.callback(repository_id=12), self.callback(resource='other'),
                       self.variable(resource='OTHER'), self.callback(run_id=0),
                       checkpoint.Target('preflight', 11, 'preflight', 'submit')):
            with self.subTest(target=target), self.assertRaises(binding.BindingError):
                binding.describe(self.repo, target)
        self.assertEqual((self.authority.reads, self.authority.writes), (0, 0))

    def test_invalid_pinned_configuration_denies(self):
        for repo in (binding.Repository(11, '../owner', 'repo', 'release test', 'RELEASE'),
                     binding.Repository(11, 'owner', '.', 'release test', 'RELEASE'),
                     binding.Repository(11, 'owner', 'repo', 'release\n', 'RELEASE'),
                     binding.Repository(11, 'owner', 'repo', 'release test', 'BAD/name'),
                     binding.Repository(12, 'owner', 'repo', 'release test', 'RELEASE')):
            with self.subTest(repo=repo), self.assertRaises(binding.BindingError):
                binding.BoundDispatcher(self.control, repo)


if __name__ == '__main__':
    unittest.main()
