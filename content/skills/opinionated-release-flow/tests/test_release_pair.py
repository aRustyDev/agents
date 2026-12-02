import copy
from dataclasses import replace
import hashlib
from pathlib import Path
import sys
import traceback
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release'))
import receipt
import release_pair
from test_receipt import sample


class ReleasePairTests(unittest.TestCase):
    def setUp(self):
        self.candidate = sample('candidate')
        self.squash = sample('squash')
        self.squash.update(stage_run_id=34, stage_job_id=32, stage_check_run_id=33,
                           stage_workflow='.github/workflows/squash-stage.yml', stage_workflow_id=41,
                           producer_workflow='.github/workflows/stable.yml', producer_workflow_id=31)
        self.assets = {'stable.tar.gz': b'actual published bytes', 'manifest.txt': b'version 1.2.3'}
        self.squash['asset_inventory'] = [
            {'name': name, 'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
            for name, data in sorted(self.assets.items())
        ]
        self.squash['inventory_digest'] = receipt.inventory_digest(self.squash['asset_inventory'])
        self.policy = release_pair.PairPolicy(
            repository_id=100, pull_request=23, base_ref='refs/heads/main',
            head_ref='refs/heads/release/v1.2.3', final_head_sha='a' * 40,
            squash_sha='f' * 40, release_version='v1.2.3',
            candidate_stage_workflow='.github/workflows/stage.yml', candidate_stage_workflow_id=21,
            squash_stage_workflow='.github/workflows/squash-stage.yml', squash_stage_workflow_id=41,
            candidate_producer_workflow='.github/workflows/build.yml', candidate_producer_workflow_id=11,
            squash_producer_workflow='.github/workflows/stable.yml', squash_producer_workflow_id=31,
            target='stage:example', release_packages=('alpha', 'beta'),
            release_notes_digest='sha256:' + '3' * 64)
        self.calls = []

    def _control(self, kind):
        def check(data):
            self.calls.append((kind, data))
            return True
        return check

    def _merge(self, policy, candidate, squash):
        self.calls.append(('merge', policy, candidate, squash))
        return True

    def run_pair(self, candidate=None, squash=None, assets=None, policy=None, **controls):
        candidate = self.candidate if candidate is None else candidate
        squash = self.squash if squash is None else squash
        if type(candidate) is dict:
            candidate = receipt.encode_receipt(candidate)
        if type(squash) is dict:
            squash = receipt.encode_receipt(squash)
        args = dict(verify_signature=self._control('signature'),
                    verify_provenance=self._control('provenance'),
                    verify_target=self._control('target'), verify_merge=self._merge)
        args.update(controls)
        return release_pair.verify_pair(policy or self.policy, candidate, squash,
                                        self.assets if assets is None else assets, **args)

    def test_different_candidate_inventory_is_allowed_and_stable_bytes_are_preserved(self):
        self.assertNotEqual(self.candidate['asset_inventory'], self.squash['asset_inventory'])
        result = self.run_pair()
        self.assertEqual(result.assets, tuple(sorted(self.assets.items())))
        self.assertEqual(result.inventory_digest, self.squash['inventory_digest'])
        self.assertEqual(result.release_notes_digest, self.policy.release_notes_digest)
        self.assertEqual((result.final_head_sha, result.squash_sha), ('a' * 40, 'f' * 40))
        self.assertEqual(result.operation_identities()[0]['kind'], 'candidate')
        self.assertEqual(result.operation_identities()[1]['assets_digest'], self.squash['inventory_digest'])
        self.assertEqual([call[0] for call in self.calls],
                         ['signature', 'provenance', 'target', 'signature', 'provenance', 'target', 'merge'])
        self.assets['manifest.txt'] = b'changed after verification'
        self.assertEqual(dict(result.assets)['manifest.txt'], b'version 1.2.3')

    def test_same_controller_paths_are_also_allowed_when_pinned(self):
        self.squash.update(stage_workflow=self.candidate['stage_workflow'],
                           stage_workflow_id=self.candidate['stage_workflow_id'],
                           producer_workflow=self.candidate['producer_workflow'],
                           producer_workflow_id=self.candidate['producer_workflow_id'])
        policy = replace(self.policy, squash_stage_workflow=self.policy.candidate_stage_workflow,
                         squash_stage_workflow_id=self.policy.candidate_stage_workflow_id,
                         squash_producer_workflow=self.policy.candidate_producer_workflow,
                         squash_producer_workflow_id=self.policy.candidate_producer_workflow_id)
        self.assertIsInstance(self.run_pair(policy=policy), release_pair.VerifiedPair)

    def test_changed_candidate_notes_require_new_review(self):
        self.candidate['release_notes_digest'] = 'sha256:' + '4' * 64
        with self.assertRaises(release_pair.PairDenied):
            self.run_pair()

    def test_missing_or_failed_independent_controls_deny(self):
        for name in ('verify_signature', 'verify_provenance', 'verify_target', 'verify_merge'):
            for response in (None, False, 1, 'yes'):
                with self.subTest(name=name, response=response):
                    self.calls = []
                    callback = None if response is None else (lambda *_, r=response: r)
                    with self.assertRaises(release_pair.PairDenied):
                        self.run_pair(**{name: callback})
        with self.assertRaises(release_pair.PairDenied):
            self.run_pair(verify_target=lambda *_: (_ for _ in ()).throw(OSError('unavailable')))

    def test_ambient_exception_does_not_leak_on_false_control_result(self):
        sentinel = 'synthetic-ambient-secret'
        def fail(*_):
            return False
        for name in ('verify_signature', 'verify_provenance', 'verify_target', 'verify_merge'):
            with self.subTest(name=name):
                try:
                    raise ValueError(sentinel)
                except ValueError:
                    try:
                        self.run_pair(**{name: fail})
                    except release_pair.PairDenied as exc:
                        self.assertTrue(exc.__suppress_context__)
                        self.assertNotIn(sentinel, traceback.format_exc())
                    else:
                        self.fail('Expected denial')

    def test_ambient_exception_does_not_leak_through_callback_denial(self):
        sentinel = 'synthetic-ambient-secret'
        def fail(*_):
            raise OSError('synthetic-callback-failure')
        for name in ('verify_signature', 'verify_provenance', 'verify_target', 'verify_merge'):
            with self.subTest(name=name):
                try:
                    raise ValueError(sentinel)
                except ValueError:
                    try:
                        self.run_pair(**{name: fail})
                    except release_pair.PairDenied as exc:
                        self.assertIsNone(exc.__cause__)
                        self.assertTrue(exc.__suppress_context__)
                        self.assertNotIn(sentinel, traceback.format_exc())
                    else:
                        self.fail('Expected denial')

    def test_callback_errors_do_not_leak_through_denial_traceback(self):
        sentinel = 'synthetic-secret-from-callback'
        for name in ('verify_signature', 'verify_provenance', 'verify_target', 'verify_merge'):
            for error_type in (OSError, release_pair.PairDenied):
                def fail(*_):
                    try:
                        raise ValueError(sentinel + '-inner')
                    except ValueError as error:
                        raise error_type(sentinel + '-outer') from error
                with self.subTest(name=name, error_type=error_type):
                    try:
                        self.run_pair(**{name: fail})
                    except release_pair.PairDenied as exc:
                        self.assertIsNone(exc.__cause__)
                        self.assertIsNone(exc.__context__)
                        self.assertNotIn(sentinel, traceback.format_exc())
                    else:
                        self.fail('Expected denial')

    def test_unverified_sibling_receipt_or_target_is_not_accepted(self):
        for name in ('verify_signature', 'verify_provenance', 'verify_target'):
            seen = []
            def second_fails(data):
                seen.append(data)
                return len(seen) == 1
            with self.subTest(name=name), self.assertRaises(release_pair.PairDenied):
                self.run_pair(**{name: second_fails})
            self.assertEqual(len(seen), 2)

    def test_exact_reviewed_pins_and_distinct_stage_jobs_are_required(self):
        changes = [
            ('repository_id', 101), ('pull_request', 24), ('base_ref', 'refs/heads/other'),
            ('head_ref', 'refs/heads/other'), ('final_head_sha', 'b' * 40),
            ('squash_sha', 'e' * 40), ('release_version', 'v1.2.4'),
            ('candidate_stage_workflow', '.github/workflows/other.yml'), ('candidate_stage_workflow_id', 22),
            ('squash_stage_workflow', '.github/workflows/other.yml'), ('squash_stage_workflow_id', 22),
            ('candidate_producer_workflow', '.github/workflows/other.yml'), ('candidate_producer_workflow_id', 99),
            ('squash_producer_workflow', '.github/workflows/other.yml'), ('squash_producer_workflow_id', 99),
            ('target', 'stage:other'), ('release_packages', ('alpha',)),
            ('release_notes_digest', 'sha256:' + '4' * 64), ('repository_id', True), ('final_head_sha', 'f' * 40),
        ]
        for field, bad in changes:
            with self.subTest(field=field, bad=bad), self.assertRaises(release_pair.PairDenied):
                self.run_pair(policy=replace(self.policy, **{field: bad}))
        for field in ('stage_run_id', 'stage_job_id', 'stage_check_run_id'):
            squash = copy.deepcopy(self.squash)
            squash[field] = self.candidate[field]
            with self.subTest(field=field), self.assertRaises(release_pair.PairDenied):
                self.run_pair(squash=squash)

    def test_only_exact_squash_inventory_matches_actual_asset_bytes(self):
        for assets in ({}, {'stable.tar.gz': b'actual published bytes'},
                       dict(self.assets, extra=b'unknown'),
                       dict(self.assets, **{'manifest.txt': b'version 1.2.4'}),
                       dict(self.assets, **{'manifest.txt': bytearray(b'version 1.2.3')})):
            with self.subTest(assets=assets), self.assertRaises(release_pair.PairDenied):
                self.run_pair(assets=assets)
        self.assertEqual(self.calls, [])

    def test_noncanonical_missing_and_swapped_receipts_deny(self):
        canonical = receipt.encode_receipt(self.candidate)
        for candidate, squash in ((canonical + b'\n', self.squash),
                                  (b'{}', self.squash), (self.squash, self.candidate),
                                  (self.candidate, self.candidate)):
            with self.subTest(candidate=candidate), self.assertRaises(release_pair.PairDenied):
                self.run_pair(candidate=candidate, squash=squash)


if __name__ == '__main__':
    unittest.main()
