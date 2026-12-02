"""Stage handoff tests; callbacks here are synthetic, not qualified controls."""

from dataclasses import replace
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import traceback
import unittest


SKILLS = Path(__file__).resolve().parents[2]
ASSETS = SKILLS / 'opinionated-release-flow' / 'assets' / 'release'
STAGE = SKILLS / 'github-workflow-planning' / 'assets' / 'stage' / '.github' / 'scripts' / 'repo-init-stage.py'
sys.path.insert(0, str(ASSETS))
import receipt
import receipt_from_authorization as builder


class ReceiptFromAuthorizationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.request = self.root / 'request'
        self.request.write_text('synthetic request')
        self.output = self.root / 'stage-final.json'
        self.adapter_output = self.root / 'owner-response.json'
        self.adapter = self.root / 'authorize'
        self.adapter.write_text('#!/bin/sh\ncat ' + repr(str(self.adapter_output)) + '\n')
        self.adapter.chmod(0o755)
        inventory = [{'name': 'asset.tar', 'size': 3, 'sha256': hashlib.sha256(b'zip').hexdigest()}]
        self.record = {
            'authorized': True, 'identity_schema': 'repo-init-stage/v2', 'mode': 'candidate',
            'repository_id': '1', 'base_repository_id': '1', 'head_repository_id': '1',
            'pull_request': '10', 'base_ref': 'refs/heads/main', 'head_ref': 'refs/heads/release/1',
            'final_head_sha': 'a' * 40, 'source_sha': 'a' * 40, 'release_version': 'v1.2.3',
            'producer_workflow': '.github/workflows/build.yml', 'producer_workflow_id': '40',
            'producer_job_id': '41', 'producer_check_run_id': '42', 'producer_run_id': '43',
            'producer_attempt': '2', 'producer_run_sha': 'b' * 40, 'producer_workflow_sha': 'c' * 40,
            'artifact_id': '44', 'archive_sha256': 'd' * 64, 'bundle_sha256': 'e' * 64,
            'attestation_digest': 'sha256:' + 'f' * 64, 'target': 'fixture:stage',
            'release_notes_digest': 'sha256:' + '1' * 64, 'bundle_path': 'bundle.zip',
            'release_packages': ['@scope/pkg'], 'asset_inventory': inventory,
            'inventory_digest': receipt.inventory_digest(inventory),
        }
        self.stage = builder.StageContext(1, '.github/workflows/stage.yml', 50,
                                          '2' * 40, '3' * 40, 51, 1, 52, 53)

    def authorize(self):
        self.adapter_output.write_text(json.dumps(self.record))
        completed = subprocess.run([sys.executable, str(STAGE), 'authorize', '--adapter', str(self.adapter),
                                    '--request', str(self.request), '--repository-id', '1',
                                    '--output', str(self.output)], capture_output=True, text=True)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        return self.output.read_bytes()

    def evidence(self, source):
        target = builder.TargetEvidence('fixture:stage', 'immutable-version-2', source, 'e' * 64,
                                        b'provider-authenticated-observation-fixture')
        digest = 'sha256:' + hashlib.sha256(target.observation_bytes).hexdigest()
        integration = builder.IntegrationEvidence('fixture:stage', target.version, source, 'e' * 64,
                                                  digest, 'success', b'trusted-integration-fixture')
        return target, integration

    def controls(self, expected_auth, target, integration):
        return {
            'verify_authorization': lambda data: data == expected_auth,
            'verify_stage_context': lambda value: value == self.stage,
            'verify_target_observation': lambda stage, value: stage == self.stage and value == target,
            'verify_integration': lambda stage, observed, value:
                stage == self.stage and observed == target and value == integration,
        }

    def test_actual_stage_output_builds_distinct_candidate_and_squash_receipts(self):
        for mode in ('candidate', 'squash'):
            with self.subTest(mode=mode):
                if mode == 'squash':
                    self.record.update(mode='squash', source_sha='9' * 40, triggering_push_run_id='70',
                                       triggering_push_attempt='1', triggering_push_before_sha='4' * 40,
                                       triggering_push_sha='5' * 40)
                auth = self.authorize()
                target, integration = self.evidence(self.record['source_sha'])
                data = builder.build_receipt(auth, self.stage, target, integration,
                                             **self.controls(auth, target, integration))
                result = receipt.parse_receipt(data)
                self.assertEqual(result['mode'], mode)
                self.assertEqual(result['source_sha'], self.record['source_sha'])
                self.assertEqual(result['serving_revision'], target.serving_revision)
                self.assertEqual(result['producer_run_sha'], 'b' * 40)
                self.assertEqual(result['producer_workflow_sha'], 'c' * 40)
                self.assertEqual(result['stage_controller_sha'], '2' * 40)
                self.assertEqual(result['stage_workflow_sha'], '3' * 40)
                self.assertEqual(result['producer_job_id'], 41)
                self.assertEqual(result['release_notes_digest'], self.record['release_notes_digest'])
                self.assertEqual(result['bundle_path'], self.record['bundle_path'])
                self.assertEqual(result['authorization_digest'], 'sha256:' + hashlib.sha256(auth).hexdigest())
                self.assertEqual(result['target_observation_digest'], integration.target_observation_digest)
                self.assertEqual(result['integration_evidence_digest'],
                                 'sha256:' + hashlib.sha256(integration.evidence_bytes).hexdigest())

    def test_distinct_stage_bundle_paths_bind_distinct_authorization_and_receipt(self):
        first_auth = self.authorize()
        target, integration = self.evidence(self.record['source_sha'])
        first = receipt.parse_receipt(builder.build_receipt(
            first_auth, self.stage, target, integration, **self.controls(first_auth, target, integration)))
        self.record['bundle_path'] = 'other/bundle.zip'
        second_auth = self.authorize()
        second = receipt.parse_receipt(builder.build_receipt(
            second_auth, self.stage, target, integration, **self.controls(second_auth, target, integration)))
        self.assertNotEqual(first['bundle_path'], second['bundle_path'])
        self.assertNotEqual(first['authorization_digest'], second['authorization_digest'])
        self.assertEqual(second['bundle_path'], 'other/bundle.zip')
        self.assertEqual(second['authorization_digest'], 'sha256:' + hashlib.sha256(second_auth).hexdigest())

    def test_missing_false_or_uncertain_independent_controls_deny(self):
        auth = self.authorize()
        target, integration = self.evidence(self.record['source_sha'])
        controls = self.controls(auth, target, integration)
        for name in controls:
            for bad in (None, lambda *_: False, lambda *_: 1):
                with self.subTest(name=name, bad=bad):
                    replaced = dict(controls)
                    replaced[name] = bad
                    with self.assertRaises(builder.ReceiptBuildDenied):
                        builder.build_receipt(auth, self.stage, target, integration, **replaced)
        controls['verify_target_observation'] = lambda *_: (_ for _ in ()).throw(OSError('unavailable'))
        with self.assertRaises(builder.ReceiptBuildDenied):
            builder.build_receipt(auth, self.stage, target, integration, **controls)

    def test_ambient_exception_does_not_leak_on_false_control_result(self):
        auth = self.authorize()
        target, integration = self.evidence(self.record['source_sha'])
        sentinel = 'synthetic-ambient-secret'
        def fail(*_):
            return False
        for name in self.controls(auth, target, integration):
            with self.subTest(name=name):
                controls = self.controls(auth, target, integration)
                controls[name] = fail
                try:
                    raise ValueError(sentinel)
                except ValueError:
                    try:
                        builder.build_receipt(auth, self.stage, target, integration, **controls)
                    except builder.ReceiptBuildDenied as exc:
                        self.assertTrue(exc.__suppress_context__)
                        self.assertNotIn(sentinel, traceback.format_exc())
                    else:
                        self.fail('Expected denial')

    def test_ambient_exception_does_not_leak_through_callback_denial(self):
        auth = self.authorize()
        target, integration = self.evidence(self.record['source_sha'])
        sentinel = 'synthetic-ambient-secret'
        def fail(*_):
            raise OSError('synthetic-callback-failure')
        for name in self.controls(auth, target, integration):
            with self.subTest(name=name):
                controls = self.controls(auth, target, integration)
                controls[name] = fail
                try:
                    raise ValueError(sentinel)
                except ValueError:
                    try:
                        builder.build_receipt(auth, self.stage, target, integration, **controls)
                    except builder.ReceiptBuildDenied as exc:
                        self.assertIsNone(exc.__cause__)
                        self.assertTrue(exc.__suppress_context__)
                        self.assertNotIn(sentinel, traceback.format_exc())
                    else:
                        self.fail('Expected denial')

    def test_callback_errors_do_not_leak_through_denial_traceback(self):
        auth = self.authorize()
        target, integration = self.evidence(self.record['source_sha'])
        sentinel = 'synthetic-secret-from-callback'
        for name in self.controls(auth, target, integration):
            for error_type in (OSError, builder.ReceiptBuildDenied):
                def fail(*_):
                    try:
                        raise ValueError(sentinel + '-inner')
                    except ValueError as error:
                        raise error_type(sentinel + '-outer') from error
                controls = self.controls(auth, target, integration)
                controls[name] = fail
                with self.subTest(name=name, error_type=error_type):
                    try:
                        builder.build_receipt(auth, self.stage, target, integration, **controls)
                    except builder.ReceiptBuildDenied as exc:
                        self.assertIsNone(exc.__cause__)
                        self.assertIsNone(exc.__context__)
                        self.assertNotIn(sentinel, traceback.format_exc())
                    else:
                        self.fail('Expected denial')

    def test_exact_target_and_integration_bytes_are_bound_to_receipt(self):
        auth = self.authorize()
        target, integration = self.evidence(self.record['source_sha'])
        first = receipt.parse_receipt(builder.build_receipt(
            auth, self.stage, target, integration, **self.controls(auth, target, integration)))
        new_target = replace(target, observation_bytes=b'another independently accepted observation')
        new_digest = 'sha256:' + hashlib.sha256(new_target.observation_bytes).hexdigest()
        new_integration = replace(integration, target_observation_digest=new_digest,
                                  evidence_bytes=b'another independently accepted suite')
        second = receipt.parse_receipt(builder.build_receipt(
            auth, self.stage, new_target, new_integration, **self.controls(auth, new_target, new_integration)))
        self.assertNotEqual(first['target_observation_digest'], second['target_observation_digest'])
        self.assertNotEqual(first['integration_evidence_digest'], second['integration_evidence_digest'])
        self.assertEqual(second['target_observation_digest'], new_digest)
        self.assertEqual(second['integration_evidence_digest'],
                         'sha256:' + hashlib.sha256(new_integration.evidence_bytes).hexdigest())

    def test_target_must_be_verified_and_match_deployed_bytes_and_revision(self):
        auth = self.authorize()
        target, integration = self.evidence(self.record['source_sha'])
        controls = self.controls(auth, target, integration)
        for changed in (replace(target, target='other'), replace(target, serving_revision='9' * 40),
                        replace(target, bundle_sha256='6' * 64), replace(target, version='other'),
                        replace(target, observation_bytes=b'different'), replace(target, observation_bytes=b'')):
            with self.subTest(changed=changed):
                with self.assertRaises(builder.ReceiptBuildDenied):
                    builder.build_receipt(auth, self.stage, changed, integration, **controls)
        controls['verify_target_observation'] = lambda *_: False
        with self.assertRaises(builder.ReceiptBuildDenied):
            builder.build_receipt(auth, self.stage, target, integration, **controls)

    def test_integration_must_pass_and_bind_exact_observation(self):
        auth = self.authorize()
        target, integration = self.evidence(self.record['source_sha'])
        controls = self.controls(auth, target, integration)
        for changed in (replace(integration, result='failure'), replace(integration, version='other'),
                        replace(integration, target='other'), replace(integration, serving_revision='9' * 40),
                        replace(integration, bundle_sha256='6' * 64),
                        replace(integration, target_observation_digest='sha256:' + '0' * 64),
                        replace(integration, evidence_bytes=b''), replace(integration, evidence_bytes=b'different')):
            with self.subTest(changed=changed):
                with self.assertRaises(builder.ReceiptBuildDenied):
                    builder.build_receipt(auth, self.stage, target, changed, **controls)

    def test_unverified_stage_context_or_changed_authorization_denies(self):
        auth = self.authorize()
        target, integration = self.evidence(self.record['source_sha'])
        controls = self.controls(auth, target, integration)
        for changed in (replace(self.stage, repository_id=2), replace(self.stage, job_id=99),
                        replace(self.stage, check_run_id=99), replace(self.stage, run_id=99),
                        replace(self.stage, attempt=2), replace(self.stage, controller_sha='9' * 40),
                        replace(self.stage, workflow_sha='9' * 40)):
            with self.subTest(changed=changed):
                with self.assertRaises(builder.ReceiptBuildDenied):
                    builder.build_receipt(auth, changed, target, integration, **controls)
        self.record = dict(self.record, release_notes_digest='sha256:' + '0' * 64)
        changed_auth = self.authorize()
        with self.assertRaises(builder.ReceiptBuildDenied):
            builder.build_receipt(changed_auth, self.stage, target, integration, **controls)

    def test_noncanonical_duplicate_missing_or_unknown_authorization_denies(self):
        auth = self.authorize()
        target, integration = self.evidence(self.record['source_sha'])
        controls = self.controls(auth, target, integration)
        missing = dict(self.record)
        del missing['producer_job_id']
        extra = dict(self.record, extra='unexpected')
        old = dict(self.record, identity_schema='repo-init-stage/v1')
        malformed = (auth.rstrip(b'\n'), auth[:-2] + b', "target": "fixture:stage"}\n',
                     *(json.dumps(item, sort_keys=True).encode() + b'\n' for item in (missing, extra, old)),
                     b'not-json', b'x' * (builder.MAX_AUTH_BYTES + 1))
        for value in malformed:
            with self.subTest(value=value[:40]):
                with self.assertRaises(builder.ReceiptBuildDenied):
                    builder.build_receipt(value, self.stage, target, integration, **controls)


if __name__ == '__main__':
    unittest.main()
