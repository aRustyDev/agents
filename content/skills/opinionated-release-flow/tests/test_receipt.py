import hashlib
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release'))
import receipt


def sample(mode='candidate'):
    inventory = [
        {'name': 'a.tar.gz', 'size': 3, 'sha256': 'a' * 64},
        {'name': 'b.tar.gz', 'size': 42, 'sha256': 'b' * 64},
    ]
    value = {
        'schema': receipt.SCHEMA, 'mode': mode,
        'repository_id': 100, 'pull_request': 23, 'base_repository_id': 100,
        'head_repository_id': 100, 'base_ref': 'refs/heads/main',
        'head_ref': 'refs/heads/release/v1.2.3', 'final_head_sha': 'a' * 40,
        'source_sha': 'a' * 40, 'release_version': 'v1.2.3',
        'producer_workflow': '.github/workflows/build.yml', 'producer_workflow_id': 11,
        'producer_job_id': 12, 'producer_check_run_id': 13, 'producer_run_id': 14,
        'producer_attempt': 2, 'producer_run_sha': '7' * 40, 'producer_workflow_sha': '8' * 40,
        'stage_controller_sha': '9' * 40, 'stage_workflow_sha': '0' * 40,
        'stage_workflow': '.github/workflows/stage.yml',
        'stage_workflow_id': 21, 'stage_job_id': 22, 'stage_check_run_id': 23,
        'stage_run_id': 24, 'stage_attempt': 3, 'artifact_id': 25,
        'archive_sha256': 'c' * 64, 'bundle_sha256': 'd' * 64,
        'bundle_path': 'dist/build-bundle.tar', 'attestation_digest': 'sha256:' + 'e' * 64,
        'authorization_digest': 'sha256:' + '5' * 64, 'target': 'stage:example',
        'target_version': '42', 'target_observation_digest': 'sha256:' + '9' * 64,
        'serving_revision': 'a' * 40, 'result': 'success', 'integration_result': 'success',
        'integration_evidence_digest': 'sha256:' + '6' * 64,
        'release_notes_digest': 'sha256:' + '3' * 64,
        'release_packages': ['alpha', 'beta'], 'asset_inventory': inventory,
        'inventory_digest': receipt.inventory_digest(inventory),
    }
    if mode == 'squash':
        value.update(source_sha='f' * 40, serving_revision='f' * 40,
                     triggering_push_run_id=30, triggering_push_attempt=1,
                         triggering_push_before_sha='1' * 40, triggering_push_sha='2' * 40)
    return value


class ReceiptContractTests(unittest.TestCase):
    def assert_rejected(self, value):
        with self.assertRaises(receipt.ReceiptError):
            receipt.encode_receipt(value)

    def test_candidate_and_squash_round_trip_are_deterministic(self):
        for mode in ('candidate', 'squash'):
            with self.subTest(mode=mode):
                value = sample(mode)
                encoded = receipt.encode_receipt(value)
                self.assertEqual(receipt.parse_receipt(encoded), value)
                self.assertEqual(receipt.encode_receipt(dict(reversed(list(value.items())))), encoded)
                self.assertEqual(encoded, json.dumps(value, ensure_ascii=True, sort_keys=True,
                                                     separators=(',', ':')).encode('ascii'))

    def test_inventory_digest_matches_stage_wrapper_canonical_format(self):
        inventory = sample()['asset_inventory']
        canonical = json.dumps(inventory, ensure_ascii=True, sort_keys=True, separators=(',', ':')).encode('utf-8')
        self.assertEqual(receipt.inventory_digest(inventory), 'sha256:' + hashlib.sha256(canonical).hexdigest())

    def test_operation_mapping_does_not_drop_stage_identity(self):
        value = sample('squash')
        self.assertEqual(receipt.operation_identity(value), {
            'kind': 'squash', 'source_sha': value['source_sha'], 'result': 'success',
            'run_id': 24, 'run_attempt': 3, 'job_id': 22, 'check_run_id': 23,
            'workflow_id': 21, 'assets_digest': value['inventory_digest'],
        })
        self.assertNotIn('assets_digest', receipt.operation_identity(sample()))

    def test_candidate_and_squash_may_have_distinct_inventories(self):
        candidate, squash = sample(), sample('squash')
        squash['asset_inventory'][0]['sha256'] = 'f' * 64
        squash['inventory_digest'] = receipt.inventory_digest(squash['asset_inventory'])
        self.assertNotEqual(candidate['inventory_digest'], squash['inventory_digest'])
        self.assertEqual(receipt.parse_receipt(receipt.encode_receipt(candidate)), candidate)
        self.assertEqual(receipt.parse_receipt(receipt.encode_receipt(squash)), squash)

    def test_scoped_packages_and_workflow_basename_prefixes_are_supported(self):
        for workflow in ('.github/workflows/_build.yml', '.github/workflows/-build.yml',
                         '.github/workflows/.build.yaml'):
            value = sample()
            value['producer_workflow'] = workflow
            value['release_packages'] = ['@scope/pkg', 'alpha']
            self.assertEqual(receipt.parse_receipt(receipt.encode_receipt(value)), value)

    def test_unrecognized_missing_or_wrong_mode_fields_fail(self):
        for alteration in ('schema', 'unknown', 'missing', 'candidate_squash_field', 'squash_missing_field'):
            value = sample('squash' if alteration == 'squash_missing_field' else 'candidate')
            if alteration == 'schema':
                value['schema'] = 'repo-init-stage-receipt/v2'
            elif alteration == 'unknown':
                value['extra'] = 'unexpected'
            elif alteration == 'missing':
                del value['stage_run_id']
            elif alteration == 'candidate_squash_field':
                value['triggering_push_run_id'] = 30
            else:
                del value['release_notes_digest']
            with self.subTest(alteration=alteration):
                self.assert_rejected(value)

    def test_each_required_field_is_mandatory_in_each_mode(self):
        for mode in ('candidate', 'squash'):
            baseline = sample(mode)
            for field in baseline:
                value = baseline.copy()
                del value[field]
                with self.subTest(mode=mode, field=field):
                    self.assert_rejected(value)

    def test_duplicate_json_keys_and_noncanonical_bytes_fail(self):
        encoded = receipt.encode_receipt(sample())
        cases = [
            encoded.replace(b'{', b'{"schema":"repo-init-stage-receipt/v1",', 1),
            encoded.replace(b'"name":"a.tar.gz"', b'"name":"a.tar.gz","name":"a.tar.gz"', 1),
            encoded + b'\n',
            b' ' + encoded,
            json.dumps(sample()).encode('ascii'),
            b'{}',
            b'\xff',
            b'NaN',
        ]
        for data in cases:
            with self.subTest(data=data[:80]):
                with self.assertRaises(receipt.ReceiptError):
                    receipt.parse_receipt(data)

    def test_exact_integer_id_and_bounds(self):
        for key in ('repository_id', 'pull_request', 'stage_run_id', 'stage_job_id',
                    'stage_check_run_id', 'stage_attempt', 'producer_job_id', 'artifact_id'):
            for bad in (True, 0, -1, '1', receipt.MAX_ID + 1):
                value = sample()
                value[key] = bad
                with self.subTest(key=key, bad=bad):
                    self.assert_rejected(value)

    def test_cross_repository_invalid_ref_and_workflow_fail(self):
        for key, bad in (
            ('head_repository_id', 101), ('base_repository_id', 101),
            ('head_ref', 'main'), ('head_ref', 'refs/heads/release/../main'),
            ('head_ref', 'refs/heads/a.lock'), ('base_ref', 'refs/tags/v1.2.3'),
            ('base_ref', 'refs/heads/main\n'), ('stage_workflow', '../stage.yml'),
            ('producer_workflow', '.github/workflows/x.yml/extra'),
        ):
            value = sample()
            value[key] = bad
            with self.subTest(key=key, bad=bad):
                self.assert_rejected(value)

    def test_source_and_actual_revision_claims_must_agree(self):
        value = sample()
        value['source_sha'] = 'f' * 40
        value['serving_revision'] = 'f' * 40
        self.assert_rejected(value)
        value = sample('squash')
        value['serving_revision'] = 'a' * 40
        self.assert_rejected(value)
        for key in ('final_head_sha', 'source_sha', 'serving_revision', 'producer_run_sha',
                    'producer_workflow_sha', 'stage_controller_sha', 'stage_workflow_sha'):
            value = sample()
            value[key] = 'A' * 40
            self.assert_rejected(value)

    def test_stable_notes_and_push_fields_are_strict(self):
        for key, bad in (('triggering_push_run_id', True), ('triggering_push_attempt', 0),
                         ('triggering_push_before_sha', '1' * 39),
                         ('triggering_push_sha', '0' * 41),
                         ('release_notes_digest', '3' * 64)):
            value = sample('squash')
            value[key] = bad
            with self.subTest(key=key):
                self.assert_rejected(value)

    def test_missing_or_failed_verdicts_and_untrusted_digest_formats_fail(self):
        for key, bad in (('result', 'failure'), ('integration_result', 'skipped'),
                         ('archive_sha256', 'sha256:' + 'c' * 64),
                         ('bundle_sha256', 'D' * 64), ('attestation_digest', 'e' * 64),
                         ('target', ''), ('target', 'stage\nother'), ('target_version', ''),
                         ('target_version', 'v\n1'), ('target_observation_digest', '9' * 64),
                         ('integration_evidence_digest', '6' * 64),
                         ('authorization_digest', '5' * 64),
                         ('release_version', 'v01.2.3')):
            value = sample()
            value[key] = bad
            with self.subTest(key=key):
                self.assert_rejected(value)

    def test_bundle_path_is_bounded_and_cannot_escape(self):
        for path in ('', '/absolute.tar', 'C:/drive.tar', '../bundle.tar', 'a/../bundle.tar',
                     './bundle.tar', 'a//bundle.tar', 'a\\bundle.tar', 'a/\x00bundle.tar',
                     'a/\u0085bundle.tar', 'a' * 1025, '\ud800'):
            value = sample()
            value['bundle_path'] = path
            with self.subTest(path=repr(path)):
                self.assert_rejected(value)
        value = sample()
        value['bundle_path'] = 'dist/\u5305.tar'
        self.assertEqual(receipt.parse_receipt(receipt.encode_receipt(value)), value)

    def test_inventory_mismatch_duplicates_and_unsafe_names_fail(self):
        for change in ('digest', 'duplicate', 'unsorted', 'unsafe', 'bool_size', 'unknown', 'bad_hash', 'empty'):
            value = sample()
            assets = value['asset_inventory']
            if change == 'digest':
                value['inventory_digest'] = 'sha256:' + '0' * 64
            elif change == 'duplicate':
                assets[1]['name'] = assets[0]['name']
            elif change == 'unsorted':
                assets.reverse()
            elif change == 'unsafe':
                assets[0]['name'] = '../escape'
            elif change == 'bool_size':
                assets[0]['size'] = True
            elif change == 'unknown':
                assets[0]['extra'] = 'unexpected'
            elif change == 'bad_hash':
                assets[0]['sha256'] = 'Z' * 64
            else:
                value['asset_inventory'] = []
            with self.subTest(change=change):
                self.assert_rejected(value)

    def test_package_set_and_input_size_are_bounded(self):
        for packages in ([], ['beta', 'alpha'], ['same', 'same'], ['../bad'], ['bad\nname'],
                         ['@scope'], ['@scope/'], ['@/pkg'], ['@scope/../pkg'], ['@scope/..'],
                         ['@scope//pkg'], ['unscoped/pkg'], ['@' + 'a' * 128 + '/' + 'b' * 128],
                         ['x'] * (receipt.MAX_ITEMS + 1)):
            value = sample()
            value['release_packages'] = packages
            self.assert_rejected(value)
        for data in (b'', b' ' * (receipt.MAX_BYTES + 1), '{}', bytearray(b'{}')):
            with self.assertRaises(receipt.ReceiptError):
                receipt.parse_receipt(data)


if __name__ == '__main__':
    unittest.main()
