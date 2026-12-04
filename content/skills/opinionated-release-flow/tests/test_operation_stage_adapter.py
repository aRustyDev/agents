import copy
from dataclasses import replace
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'assets/release'),
                str(ROOT.parent / 'github-environment-planning/assets/release-protection')]
import graph_evidence
import job_witness
import operation_stage_adapter as adapter
import operations
import receipt
import test_stage_receipt_verifier as stage_fixture


class OperationStageAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stage_fixture.StageReceiptVerifierTests.setUpClass()

    @classmethod
    def tearDownClass(cls):
        stage_fixture.StageReceiptVerifierTests.tearDownClass()

    def setUp(self):
        self.fixture = stage_fixture.StageReceiptVerifierTests('test_valid_signed_identity_and_exact_completed_attempt')
        self.fixture.setUp()
        self.github = object()
        self.snapshot = {'repository_id': 100, 'ref': 'refs/heads/main'}
        self.identity = receipt.operation_identity(self.fixture.record)
        self.pins = adapter.StagePins(
            repository='fixture/repo', repository_id=100, default_ref='refs/heads/main',
            workflow_path='.github/workflows/stage.yml', workflow_id=21, workflow_sha='0' * 40,
            job_name='stage', environment='stage', event_names=('workflow_dispatch',))
        self.calls = []

    def material(self, snapshot, identity, run, github):
        self.calls.append('material')
        return adapter.ReceiptMaterial(self.fixture.data, self.fixture.envelope)

    def expected(self, snapshot, identity, run, github):
        self.calls.append('expected')
        return self.fixture.expected

    def controller(self, snapshot, expected, github):
        self.calls.append('controller')
        return True

    def lookup(self, github, expected):
        self.calls.append('lookup')
        return self.fixture.lookup(expected)

    def provenance(self, snapshot, data, github):
        self.calls.append('provenance')
        return data == self.fixture.data

    def target(self, snapshot, data, github):
        self.calls.append('target')
        return data == self.fixture.data

    def release_context(self, snapshot, data, github):
        self.calls.append('release_context')
        return data == self.fixture.data

    def provider(self, **overrides):
        args = dict(resolve_material=self.material, resolve_expected=self.expected,
                    verify_controller=self.controller, lookup_completed_attempt=self.lookup,
                    verify_provenance=self.provenance, verify_target=self.target,
                    verify_release_context=self.release_context,
                    key_sha256=self.fixture.key_sha256, openssl=self.fixture.openssl)
        args.update(overrides)
        return adapter.StageEvidenceProvider({'candidate': self.pins, 'squash': self.pins},
                                             self.fixture.public, **args)

    def verify(self, provider=None, snapshot=None, identity=None, run=None, github=None):
        return (provider or self.provider()).verify_stage_receipt(
            self.snapshot if snapshot is None else snapshot,
            self.identity if identity is None else identity,
            self.fixture.run if run is None else run,
            self.github if github is None else github)

    def test_exact_operation_identity_and_authenticated_witness_succeed(self):
        self.assertTrue(self.verify())
        self.assertEqual(self.calls, ['expected', 'controller', 'material', 'lookup', 'provenance', 'target',
                                      'release_context'])

    def test_missing_configured_controls_and_unpinned_keys_are_rejected(self):
        for pin in (None, '', 'A' * 64):
            with self.subTest(pin=pin), self.assertRaises(ValueError):
                self.provider(key_sha256=pin)
        self.assertFalse(self.verify(provider=self.provider(key_sha256='0' * 64)))
        for name in ('resolve_material', 'resolve_expected', 'verify_controller',
                     'lookup_completed_attempt', 'verify_provenance', 'verify_target', 'verify_release_context'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.provider(**{name: None})
        with self.assertRaises(ValueError):
            adapter.StageEvidenceProvider({'candidate': self.pins}, self.fixture.public,
                resolve_material=self.material, resolve_expected=self.expected,
                verify_controller=self.controller, lookup_completed_attempt=self.lookup,
                verify_provenance=self.provenance, verify_target=self.target,
                verify_release_context=self.release_context, key_sha256=self.fixture.key_sha256)
        with self.assertRaises(ValueError):
            self.provider(openssl='openssl')

    def test_snapshot_and_operation_identity_must_match_signed_receipt_exactly(self):
        for altered in (dict(self.identity, run_id=25), dict(self.identity, run_attempt=True),
                        dict(self.identity, kind='squash'), dict(self.identity, extra='untrusted')):
            with self.subTest(identity=altered):
                self.assertFalse(self.verify(identity=altered))
        self.assertFalse(self.verify(snapshot={'repository_id': 101, 'ref': 'refs/heads/main'}))
        self.assertFalse(self.verify(snapshot={'repository_id': 100, 'ref': 'refs/heads/other'}))

    def test_run_and_reviewed_pins_cannot_be_substituted(self):
        for key, value in (('run_attempt', 2), ('workflow_id', 22), ('head_sha', '8' * 40),
                           ('conclusion', 'failure'), ('event', 'push'),
                           ('repository', {'id': 101, 'full_name': 'fixture/repo'})):
            altered = copy.deepcopy(self.fixture.run)
            altered[key] = value
            with self.subTest(key=key):
                self.assertFalse(self.verify(run=altered))
        wrong = replace(self.fixture.expected, workflow_sha='8' * 40)
        self.assertFalse(self.verify(provider=self.provider(resolve_expected=lambda *_: wrong)))
        wrong = replace(self.fixture.expected, job_name='sibling')
        self.assertFalse(self.verify(provider=self.provider(resolve_expected=lambda *_: wrong)))
        self.assertFalse(self.verify(provider=self.provider(verify_controller=lambda *_: 1)))

    def test_material_and_independent_callbacks_fail_closed(self):
        changed = copy.deepcopy(self.fixture.record)
        changed['target_version'] = '43'
        bad_raw = receipt.encode_receipt(changed)
        wrong_witness = self.fixture.sign(self.fixture.data,
                                           replace(self.fixture.expected, check_run_id=24, job_id=25))
        for material in (None, adapter.ReceiptMaterial(bad_raw, self.fixture.envelope),
                         adapter.ReceiptMaterial(self.fixture.data, wrong_witness)):
            with self.subTest(material=material):
                self.assertFalse(self.verify(provider=self.provider(resolve_material=lambda *_, m=material: m)))
        for name in ('verify_controller', 'verify_provenance', 'verify_target', 'verify_release_context'):
            for value in (False, 1, None):
                with self.subTest(name=name, value=value):
                    self.assertFalse(self.verify(provider=self.provider(**{name: lambda *_, v=value: v})))
        self.assertFalse(self.verify(provider=self.provider(
            lookup_completed_attempt=lambda *_: (_ for _ in ()).throw(OSError('unavailable')))))

    def test_signed_receipt_for_different_pr_is_rejected_by_release_context(self):
        changed = copy.deepcopy(self.fixture.record)
        changed['pull_request'] = 24
        raw = receipt.encode_receipt(changed)
        self.assertEqual(receipt.operation_identity(changed), self.identity)
        material = adapter.ReceiptMaterial(raw, self.fixture.sign(raw, self.fixture.expected))
        provider = self.provider(resolve_material=lambda *_: material,
                                 verify_provenance=lambda *_: True,
                                 verify_target=lambda *_: True,
                                 verify_release_context=lambda _, data, github:
                                     receipt.parse_receipt(data)['pull_request'] == 23)
        self.assertFalse(self.verify(provider=provider))

    def test_publisher_requires_exact_signed_receipt_not_only_operation_identity(self):
        provider = self.provider()
        verify = lambda data: provider.verify_publisher_receipt(
            self.snapshot, data, self.fixture.run, self.github)
        self.assertTrue(verify(self.fixture.data))
        for field, value in (('pull_request', 24), ('authorization_digest', 'sha256:' + '1' * 64),
                             ('release_notes_digest', 'sha256:' + '2' * 64)):
            with self.subTest(field=field):
                changed = copy.deepcopy(self.fixture.record)
                changed[field] = value
                self.assertEqual(receipt.operation_identity(changed), self.identity)
                self.assertFalse(verify(receipt.encode_receipt(changed)))
        self.assertFalse(verify(bytearray(self.fixture.data)))
        self.assertFalse(verify(self.fixture.data + b' '))

    def test_publisher_captures_one_material_for_comparison_and_signature(self):
        changed = copy.deepcopy(self.fixture.record)
        changed['pull_request'] = 24
        changed_bytes = receipt.encode_receipt(changed)
        other = adapter.ReceiptMaterial(changed_bytes, self.fixture.sign(changed_bytes, self.fixture.expected))
        original = adapter.ReceiptMaterial(self.fixture.data, self.fixture.envelope)
        calls = []

        def changing_resolver(*_):
            calls.append(True)
            return original if len(calls) == 1 else other

        provider = self.provider(resolve_material=changing_resolver)
        self.assertTrue(provider.verify_publisher_receipt(
            self.snapshot, self.fixture.data, self.fixture.run, self.github))
        self.assertEqual(len(calls), 1)
        self.assertFalse(provider.verify_publisher_receipt(
            self.snapshot, self.fixture.data, self.fixture.run, self.github))
        self.assertEqual(len(calls), 2)

        wrong_witness = adapter.ReceiptMaterial(self.fixture.data, other.witness)
        provider = self.provider(resolve_material=lambda *_: wrong_witness)
        self.assertFalse(provider.verify_publisher_receipt(
            self.snapshot, self.fixture.data, self.fixture.run, self.github))

    def test_publisher_accepts_signed_squash_receipt_with_independent_controls(self):
        from test_receipt import sample
        raw = receipt.encode_receipt(sample('squash'))
        material = adapter.ReceiptMaterial(raw, self.fixture.sign(raw, self.fixture.expected))
        provider = self.provider(resolve_material=lambda *_: material,
                                 verify_provenance=lambda _, data, __: data == raw,
                                 verify_target=lambda _, data, __: data == raw,
                                 verify_release_context=lambda _, data, __: data == raw)
        self.assertTrue(provider.verify_publisher_receipt(
            self.snapshot, raw, self.fixture.run, self.github))

    def test_publisher_fails_closed_when_controls_unavailable(self):
        for name in ('resolve_material', 'resolve_expected', 'verify_controller',
                     'lookup_completed_attempt', 'verify_provenance', 'verify_target',
                     'verify_release_context'):
            with self.subTest(name=name):
                def unavailable(*_):
                    raise OSError('unavailable')
                provider = self.provider(**{name: unavailable})
                self.assertFalse(provider.verify_publisher_receipt(
                    self.snapshot, self.fixture.data, self.fixture.run, self.github))

    def test_publisher_captures_caller_objects_and_witness_before_later_mutation(self):
        observation = self.fixture.lookup(self.fixture.expected)
        original_verifier = adapter.stage_receipt_verifier.verify_stage_receipt

        def material(snapshot, identity, run, github):
            self.snapshot['ref'] = 'refs/heads/changed'
            self.fixture.run['id'] = 999
            return adapter.ReceiptMaterial(self.fixture.data, self.fixture.envelope)

        def verifier(*args, **kwargs):
            self.fixture.envelope['signature'] = 'changed after capture'
            return original_verifier(*args, **kwargs)

        provider = self.provider(resolve_material=material,
                                 lookup_completed_attempt=lambda *_: observation,
                                 verify_release_context=lambda snapshot, data, github:
                                     snapshot['ref'] == 'refs/heads/main' and data == self.fixture.data)
        with mock.patch.object(adapter.stage_receipt_verifier, 'verify_stage_receipt', side_effect=verifier):
            self.assertTrue(provider.verify_publisher_receipt(
                self.snapshot, self.fixture.data, self.fixture.run, self.github))

    def test_actual_operation_verifier_accepts_only_exact_backed_identity(self):
        fixture = self.fixture
        class GitHub:
            origin = 'https://api.github.com'

            def get(self, path):
                return copy.deepcopy(fixture.run)

            def list_attempt_jobs(self, owner, repo, repository_id, run_id, attempt, *, max_jobs):
                return graph_evidence.JobListing(run_id, attempt, len(fixture.jobs),
                                                 tuple(copy.deepcopy(fixture.jobs)), fixture.complete)

        cfg = operations.OperationConfig('fixture', 'repo', 100, 'main', 9, 10, 11, 'release',
                                         7, '.github/workflows/observer.yml', 21, 5)
        core = operations.OperationVerifier(cfg, self.provider())
        core._stage(GitHub(), self.snapshot, self.identity, 'candidate', 'a' * 40, None)
        altered = dict(self.identity, check_run_id=24)
        with self.assertRaises(operations.OperationDenied):
            core._stage(GitHub(), self.snapshot, altered, 'candidate', 'a' * 40, None)


if __name__ == '__main__':
    unittest.main()
