import base64
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import sys
import unittest

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'assets/release'))
import proposal_issuance as proposal


def digest_manifest(files):
    inventory = [{'path': path, 'size': len(files[path]), 'sha256': hashlib.sha256(files[path]).hexdigest()}
                 for path in sorted(files)]
    raw = json.dumps(inventory, sort_keys=True, ensure_ascii=True, separators=(',', ':')).encode('ascii')
    return 'sha256:' + hashlib.sha256(raw).hexdigest()


class Ticket:
    """Test double only: no durability or independent writer protection."""
    def __init__(self):
        self.state = 'pending'
        self.confirmations = 0
        self.lose_on = None
        self.response = None
        self.material = None

    def confirm(self):
        self.confirmations += 1
        return self.state in ('pending', 'issuance-pending') and self.confirmations != self.lose_on

    def record_response(self, sha, digest):
        self.response = (sha, digest)
        return True

    def mark_issuance_pending(self, sha, digest):
        self.state = 'issuance-pending'
        self.material = (sha, digest)
        return True

    def quarantine(self):
        self.state = 'quarantined'
        return True


class Guard:
    def __init__(self):
        self.ticket = Ticket()
        self.started = False
        self.binding = None

    def begin(self, binding):
        if self.started:
            raise ValueError('pending write')
        self.started = True
        self.binding = binding
        return self.ticket


class Client(proposal.GitHubProposalClient):
    def __init__(self):
        super().__init__('fixture/repo', 123, 'fixture-token')
        self.calls = []
        self.mode = 'ok'

    def _send(self, data):
        self.calls.append(data)
        if self.mode == 'timeout':
            raise TimeoutError('synthetic credential marker')
        payload = json.loads(data)
        request = payload['variables']['input']
        if self.mode == 'stale':
            return json.dumps({'errors': [{'message': 'expected head mismatch'}]}).encode()
        if self.mode == 'partial':
            return b'{"data":{"createCommitOnBranch":{"commit":{"oid":"' + b'a' * 40 + b'"}}}}'
        oid = 'd' * 40
        return json.dumps({'data': {'createCommitOnBranch': {'clientMutationId': request['clientMutationId'],
                           'commit': {'oid': oid}, 'ref': {'name': request['branch']['branchName'],
                           'target': {'oid': oid}}}}}).encode()


class ProposalIssuanceTests(unittest.TestCase):
    def setUp(self):
        self.files = {'CHANGELOG.md': b'# release\n', 'Cargo.toml': b'[package]\nversion="1.2.3"\n'}
        self.policy = proposal.Policy(repository='fixture/repo', repository_id=123, app_id=55,
            installation_id=66, base_ref='refs/heads/main', base_sha='a' * 40,
            proposal_ref='refs/heads/release/v1.2.3', expected_head_sha='b' * 40,
            release_version='v1.2.3', writer_workflow='.github/workflows/release-proposal.yml',
            writer_workflow_id=71, writer_workflow_sha='c' * 40, writer_run_sha='e' * 40,
            writer_run_id=72, writer_attempt=1, writer_job_id=73, writer_check_run_id=74,
            allowed_paths=tuple(sorted(self.files)), manifest_digest=digest_manifest(self.files),
            message_body='Release updates')
        self.client, self.guard = Client(), Guard()
        self.controls = {'guard': self.guard, 'authorize': lambda *a: True,
                         'verify_app_identity': lambda *a: True,
                         'verify_response_attribution': lambda *a: True,
                         'verify_signature': lambda *a: True,
                         'verify_committed_changes': lambda *a: True}

    def issue(self, **overrides):
        controls = dict(self.controls)
        controls.update(overrides)
        return proposal.issue(self.policy, self.files, self.client, **controls)

    def test_exact_manifest_request_and_unsigned_issuance_material(self):
        prepared = proposal.prepare(self.policy, self.files)
        body = json.loads(prepared.request_body)
        request = body['variables']['input']
        self.assertEqual(request['expectedHeadOid'], self.policy.expected_head_sha)
        self.assertEqual(request['branch'], {'repositoryNameWithOwner': 'fixture/repo',
                                              'branchName': 'release/v1.2.3'})
        self.assertEqual(request['message']['headline'], 'chore(release): v1.2.3')
        self.assertEqual({x['path']: base64.b64decode(x['contents']) for x in request['fileChanges']['additions']},
                         self.files)
        material = self.issue()
        self.assertEqual(material['commit_sha'], 'd' * 40)
        self.assertEqual(material['subject'], ('repo-init/git-commit/123/' + 'd' * 40 + '\n').encode())
        predicate = json.loads(material['predicate'])
        self.assertEqual(predicate['app_id'], 55)
        self.assertEqual(predicate['installation_id'], 66)
        self.assertEqual(predicate['source_ref'], self.policy.proposal_ref)
        self.assertEqual(predicate['commit_sha'], 'd' * 40)
        self.assertEqual(predicate['writer_attempt'], 1)
        self.assertEqual(self.guard.ticket.state, 'issuance-pending')
        self.assertEqual(self.guard.ticket.response[0], 'd' * 40)
        self.assertNotIn('fixture-token', repr(material))
        with self.assertRaises(proposal.ProposalDenied):
            self.issue()
        self.assertEqual(len(self.client.calls), 1)

    def test_unreviewed_paths_or_content_never_start_a_write(self):
        for files in ({'CHANGELOG.md': b'changed', 'Cargo.toml': self.files['Cargo.toml']},
                      dict(self.files, **{'.github/workflows/release.yml': b'x'}),
                      {'../escape': b'x'}, {'CHANGELOG.md': b''}):
            with self.subTest(files=list(files)), self.assertRaises(proposal.ProposalDenied):
                proposal.issue(self.policy, files, self.client, **self.controls)
        self.assertFalse(self.guard.started)
        self.assertEqual(self.client.calls, [])

    def test_ancestor_and_descendant_paths_block_before_reservation(self):
        files = {'dir': b'a', 'dir-sibling': b'b', 'dir/file': b'c'}
        policy = replace(self.policy, allowed_paths=tuple(sorted(files)), manifest_digest=digest_manifest(files))
        with self.assertRaises(proposal.ProposalDenied):
            proposal.issue(policy, files, self.client, **self.controls)
        self.assertFalse(self.guard.started)
        self.assertEqual(self.client.calls, [])

    def test_partial_stale_and_timeout_quarantine_without_retry(self):
        for mode in ('timeout', 'partial', 'stale'):
            self.setUp()
            self.client.mode = mode
            with self.subTest(mode=mode), self.assertRaises(proposal.ProposalUncertain):
                self.issue()
            self.assertEqual(self.guard.ticket.state, 'quarantined')
            with self.assertRaises(proposal.ProposalDenied):
                self.issue()
            self.assertEqual(len(self.client.calls), 1)

    def test_graphql_client_uses_only_fixed_host_and_does_not_return_token(self):
        client = proposal.GitHubProposalClient('fixture/repo', 123, 'fixture-token')
        calls = []
        class Response:
            status = 200
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self, limit): return b'{"data":{}}'
        class Opener:
            def open(self, request, timeout):
                calls.append((request, timeout))
                return Response()
        client._opener = Opener()
        self.assertEqual(client._send(b'{}'), b'{"data":{}}')
        request, timeout = calls[0]
        self.assertEqual(request.full_url, 'https://api.github.com/graphql')
        self.assertEqual(request.get_method(), 'POST')
        self.assertEqual(timeout, 30)
        self.assertNotIn('fixture-token', repr(client._send(b'{}')))

    def test_post_send_rechecks_and_guard_loss_quarantine(self):
        for control in ('verify_response_attribution', 'verify_signature', 'verify_committed_changes'):
            self.setUp()
            with self.subTest(control=control), self.assertRaises(proposal.ProposalUncertain):
                self.issue(**{control: lambda *a: False})
            self.assertEqual(len(self.client.calls), 1)
            self.assertEqual(self.guard.ticket.state, 'quarantined')
        for confirm in (3, 4, 5):
            self.setUp()
            self.guard.ticket.lose_on = confirm
            with self.subTest(confirm=confirm), self.assertRaises(proposal.ProposalUncertain):
                self.issue()
            self.assertEqual(self.guard.ticket.state, 'quarantined')

    def test_auth_or_app_failure_prevents_send_and_remains_quarantined(self):
        for control in ('authorize', 'verify_app_identity'):
            self.setUp()
            with self.subTest(control=control), self.assertRaises(proposal.ProposalUncertain):
                self.issue(**{control: lambda *a: False})
            self.assertEqual(self.client.calls, [])
            self.assertEqual(self.guard.ticket.state, 'quarantined')

    def test_callback_exception_is_redacted_without_chaining(self):
        def fail(*args):
            raise RuntimeError('synthetic credential marker')
        with self.assertRaises(proposal.ProposalUncertain) as context:
            self.issue(verify_response_attribution=fail)
        self.assertNotIn('synthetic credential marker', str(context.exception))
        self.assertIsNone(context.exception.__cause__)
        self.assertIsNone(context.exception.__context__)
        self.assertEqual(self.guard.ticket.state, 'quarantined')

    def test_independent_writer_pins_are_in_operation_binding(self):
        base = proposal.prepare(self.policy, self.files)
        for field, value in (('writer_workflow_sha', '9' * 40), ('writer_run_sha', '8' * 40),
                             ('writer_job_id', 88), ('writer_check_run_id', 89), ('writer_attempt', 2),
                             ('base_sha', '7' * 40), ('expected_head_sha', '6' * 40)):
            with self.subTest(field=field):
                other = proposal.prepare(replace(self.policy, **{field: value}), self.files)
                self.assertNotEqual(base.operation_id, other.operation_id)
                self.assertNotEqual(base.binding, other.binding)


if __name__ == '__main__':
    unittest.main()
