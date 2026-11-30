import sys
import tempfile
from pathlib import Path
import unittest
from unittest import mock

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
        self.writes = 0

    def read(self):
        return self.record

    def compare_and_swap(self, expected, replacement):
        if self.record != expected:
            return False
        self.record = replacement
        self.writes += 1
        return True


class FakeClient:
    def __init__(self, authority):
        self.authority = authority
        self.calls = []
        self.repository = {'id': 11, 'full_name': 'owner/repo'}
        self.variable = 'false'
        self.expected_target = None
        self.fail_write = False

    def get(self, path):
        self.calls.append(('GET', path, None))
        if path == '/repos/owner/repo':
            return self.repository
        if path == '/repos/owner/repo/actions/variables/RELEASE':
            return {'name': 'RELEASE', 'value': self.variable}
        raise AssertionError('Unexpected path')

    def post(self, path, body):
        self.calls.append(('POST', path, body))
        self.assert_reserved()
        if self.fail_write:
            raise OSError('sensitive provider detail')

    def patch_variable(self, path, body):
        self.calls.append(('PATCH', path, body))
        self.assert_reserved()
        if self.fail_write:
            raise OSError('sensitive provider detail')
        self.variable = body['value']

    def assert_reserved(self):
        if self.authority.record.phase != 'intent' or self.authority.record.target != self.expected_target:
            raise AssertionError('Request was not constructed from the reserved target')


class BindingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.authority = FakeAuthority()
        cp = checkpoint.Checkpoint(self.authority, lambda: SNAPSHOT, DOMAIN, repository_id=11)
        self.control = checkpoint_lock.SerializedCheckpoint(cp, str((Path(self.tmp.name) / 'checkpoint.lock').resolve()))
        self.repo = binding.Repository(11, 'owner', 'repo', 'release test', 'RELEASE')
        self.client = FakeClient(self.authority)
        self.dispatcher = binding.BoundDispatcher(self.control, self.repo, self.client)

    def callback(self, **changes):
        from dataclasses import replace
        return replace(checkpoint.Target('callback', 11, 'release test', 'approve', 42, 1, 66, 77), **changes)

    def variable(self, **changes):
        from dataclasses import replace
        return replace(checkpoint.Target('repository_variable', 11, 'RELEASE', 'set_true', before='false'), **changes)

    def test_callback_is_constructed_from_reserved_target(self):
        target = self.callback()
        self.client.expected_target = target
        self.assertIsNone(self.dispatcher.execute(target))
        self.assertEqual(self.client.calls, [
            ('GET', '/repos/owner/repo', None),
            ('POST', '/repos/owner/repo/actions/runs/42/deployment_protection_rule',
             {'environment_name': 'release test', 'state': 'approved'})])
        # GitHub's callback request omits attempt, deployment and protected-job
        # IDs; this binding does not prove that GitHub applies it to the target.
        self.assertEqual(self.authority.record.target, target)
        self.assertEqual(self.authority.record.phase, 'intent')

    def test_rejection_uses_rejected_state(self):
        target = self.callback(action='reject')
        self.client.expected_target = target
        self.dispatcher.execute(target)
        self.assertEqual(self.client.calls[-1][2]['state'], 'rejected')

    def test_dispatch_uses_same_target_object_reserved_by_checkpoint(self):
        target = self.callback()
        self.client.expected_target = target
        original = binding._send_target
        def inspect(client, repo, bound):
            self.assertIs(bound, self.authority.record.target)
            self.assertIsNot(bound, target)
            return original(client, repo, bound)
        with mock.patch.object(binding, '_send_target', side_effect=inspect):
            self.dispatcher.execute(target)

    def test_variable_is_derived_from_target_and_checked_before_and_after(self):
        target = self.variable()
        self.client.expected_target = target
        self.dispatcher.execute(target)
        self.assertEqual(self.client.calls, [
            ('GET', '/repos/owner/repo', None),
            ('GET', '/repos/owner/repo/actions/variables/RELEASE', None),
            ('PATCH', '/repos/owner/repo/actions/variables/RELEASE', {'value': 'true'}),
            ('GET', '/repos/owner/repo', None),
            ('GET', '/repos/owner/repo/actions/variables/RELEASE', None)])
        self.assertEqual(self.authority.record.target, target)

    def test_substituted_repository_environment_or_variable_never_reserves_or_calls(self):
        for target in (self.callback(repository_id=12), self.callback(resource='other'),
                       self.variable(resource='OTHER'), self.callback(run_id=0),
                       checkpoint.Target('preflight', 11, 'preflight', 'submit')):
            with self.subTest(target=target), self.assertRaises(binding.BindingError):
                self.dispatcher.execute(target)
            self.assertEqual(self.authority.writes, 0)
            self.assertEqual(self.client.calls, [])

    def test_repository_swap_never_writes(self):
        self.client.repository = {'id': 12, 'full_name': 'owner/repo'}
        with self.assertRaises(binding.BindingError):
            self.dispatcher.execute(self.callback())
        self.assertFalse(any(call[0] in ('PATCH', 'POST') for call in self.client.calls))
        self.assertEqual(self.authority.record.phase, 'intent')

    def test_stale_variable_never_writes(self):
        self.client.variable = 'true'
        with self.assertRaises(binding.BindingError):
            self.dispatcher.execute(self.variable())
        self.assertFalse(any(call[0] in ('PATCH', 'POST') for call in self.client.calls))
        self.assertEqual(self.authority.record.phase, 'intent')

    def test_lost_write_response_keeps_target_and_redacts_provider_error(self):
        target = self.callback()
        self.client.expected_target = target
        self.client.fail_write = True
        with self.assertRaises(binding.BindingError) as error:
            self.dispatcher.execute(target)
        self.assertNotIn('sensitive', str(error.exception))
        self.assertEqual(self.authority.record.target, target)
        with self.assertRaises(binding.BindingError):
            self.dispatcher.execute(target)
        self.assertEqual(sum(call[0] == 'POST' for call in self.client.calls), 1)

    def test_transport_binding_error_is_also_redacted(self):
        target = self.callback()
        def fail(path):
            raise binding.BindingError('sensitive provider detail')
        self.client.get = fail
        with self.assertRaises(binding.BindingError) as error:
            self.dispatcher.execute(target)
        self.assertNotIn('sensitive', str(error.exception))
        self.assertEqual(self.authority.record.phase, 'intent')

    def test_invalid_pinned_configuration_denies(self):
        for repo in (binding.Repository(11, '../owner', 'repo', 'release test', 'RELEASE'),
                     binding.Repository(11, 'owner', '.', 'release test', 'RELEASE'),
                     binding.Repository(11, 'owner', 'repo', 'release\n', 'RELEASE'),
                     binding.Repository(11, 'owner', 'repo', 'release test', 'BAD/name')):
            with self.subTest(repo=repo), self.assertRaises(binding.BindingError):
                binding.BoundDispatcher(self.control, repo, self.client)


if __name__ == '__main__':
    unittest.main()
