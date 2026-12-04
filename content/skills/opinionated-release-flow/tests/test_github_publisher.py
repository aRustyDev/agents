import contextlib
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import traceback
import types
import unittest
from unittest import mock
from urllib import error

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release'))
import github_publisher as publisher
import receipt
from test_receipt import sample


class FakeGitHub:
    """Deterministic API simulator; it cannot qualify actual GitHub behavior."""
    def __init__(self):
        self.writes = []
        self.refs = {}
        self.tags = {}
        self.releases_by_id = {}
        self.release_assets = {}
        self.uncertain = None
        self.repo_id = 100

    def repository(self):
        return {'id': self.repo_id, 'owner': {'id': 101}, 'full_name': 'owner/repo'}

    def ref(self, tag):
        return copy.deepcopy(self.refs.get(tag))

    def tag_object(self, sha):
        return copy.deepcopy(self.tags[sha])

    def _write(self, name):
        self.writes.append(name)
        if self.uncertain == name:
            self.uncertain = None
            raise publisher.WriteUncertain('lost response')

    def create_tag_object(self, tag, source, message, tagger):
        sha = '1' * 40
        self.tags[sha] = {'sha': sha, 'tag': tag, 'message': message,
                          'object': {'type': 'commit', 'sha': source}, 'tagger': copy.deepcopy(tagger)}
        self._write('create-tag-object')
        return {'sha': sha}

    def create_tag_ref(self, tag, sha):
        self.refs[tag] = {'ref': 'refs/tags/' + tag, 'object': {'type': 'tag', 'sha': sha}}
        self._write('create-tag-ref')

    def releases(self):
        return copy.deepcopy(list(self.releases_by_id.values()))

    def release(self, rid):
        return copy.deepcopy(self.releases_by_id[rid])

    def assets(self, rid):
        return copy.deepcopy(self.release_assets[rid])

    def create_draft(self, tag, notes):
        self.releases_by_id[7] = {'id': 7, 'tag_name': tag, 'name': tag, 'body': notes,
                                  'draft': True, 'prerelease': False, 'immutable': False}
        self.release_assets[7] = []
        self._write('create-draft')

    def upload_asset(self, rid, name, data):
        self.release_assets[rid].append({
            'id': len(self.release_assets[rid]) + 1, 'name': name, 'state': 'uploaded',
            'size': len(data), 'digest': 'sha256:' + hashlib.sha256(data).hexdigest()})
        self._write('upload-asset')

    def publish(self, rid):
        self.releases_by_id[rid]['draft'] = False
        self.releases_by_id[rid]['immutable'] = True
        self._write('publish')


@contextlib.contextmanager
def fake_guard():
    yield lambda: True


class FakeWitness:
    """In-memory test double; supplies no independent durability or custody."""
    def __init__(self):
        self.values = {}

    def read(self, identity):
        return copy.deepcopy(self.values.get(identity))

    def reserve(self, identity, value):
        if identity in self.values:
            return False
        self.values[identity] = copy.deepcopy(value)
        return True

    def seal(self, identity, expected):
        if self.values.get(identity) != expected or expected['phase'] != 'prepared':
            return False
        self.values[identity] = dict(expected, phase='sealed')
        return True


class PublishTests(unittest.TestCase):
    def setUp(self):
        self.api = FakeGitHub()
        self.witness = FakeWitness()
        self.release_witness = FakeWitness()
        self.candidate, self.squash = sample(), sample('squash')
        self.asset_bytes = {'a.tar.gz': b'one', 'b.tar.gz': b'two'}
        self.notes = 'Reviewed release notes\n'
        self.squash['asset_inventory'] = [
            {'name': name, 'size': len(value), 'sha256': hashlib.sha256(value).hexdigest()}
            for name, value in sorted(self.asset_bytes.items())]
        self.squash['inventory_digest'] = receipt.inventory_digest(self.squash['asset_inventory'])
        self.squash['release_notes_digest'] = 'sha256:' + hashlib.sha256(self.notes.encode()).hexdigest()
        self.candidate['release_notes_digest'] = self.squash['release_notes_digest']
        self.candidate_bytes = receipt.encode_receipt(self.candidate)
        self.squash_bytes = receipt.encode_receipt(self.squash)
        self.calls = []

    def verified(self, candidate, squash, assets):
        self.calls.append('pair')
        return types.SimpleNamespace(candidate_receipt=candidate, squash_receipt=squash,
                                     final_head_sha=self.squash['final_head_sha'],
                                     squash_sha=self.squash['source_sha'],
                                     inventory_digest=self.squash['inventory_digest'],
                                     release_notes_digest=self.squash['release_notes_digest'],
                                     assets=tuple(sorted(assets.items())))

    def run_publish(self, **override):
        opts = {'candidate_receipt': self.candidate_bytes, 'squash_receipt': self.squash_bytes,
                'assets': self.asset_bytes, 'notes': self.notes,
                'pair_verifier': self.verified, 'writer_guard': fake_guard,
                'authorize': lambda _effect, _pair: True,
                'verify_publication': lambda _pair, _rid: True,
                'tag_witness': self.witness,
                'release_witness': self.release_witness,
                'tagger': {'name': 'Fixture', 'email': 'fixture@example.invalid', 'date': '2026-01-01T00:00:00Z'}}
        opts.update(override)
        return publisher.publish_stable(self.api, **opts)

    def test_publishes_exact_stable_bytes_and_reconciles_idempotently(self):
        result = self.run_publish()
        self.assertEqual(result['source_sha'], self.squash['source_sha'])
        self.assertEqual(self.api.writes, ['create-tag-object', 'create-tag-ref', 'create-draft',
                                           'upload-asset', 'upload-asset', 'publish'])
        self.assertGreaterEqual(self.calls.count('pair'), len(self.api.writes))
        self.api.writes.clear()
        self.assertEqual(self.run_publish(), result)
        self.assertEqual(self.api.writes, [])

    def test_missing_controls_and_mismatched_bytes_do_no_writes(self):
        cases = [
            {'pair_verifier': None}, {'writer_guard': None}, {'authorize': None},
            {'verify_publication': None}, {'authorize': lambda _e, _p: False},
            {'tag_witness': None},
            {'release_witness': None},
            {'pair_verifier': lambda *_: None}, {'notes': 'wrong notes'},
            {'assets': {'a.tar.gz': b'bad', 'b.tar.gz': b'two'}},
        ]
        for case in cases:
            with self.subTest(case=list(case)):
                self.api = FakeGitHub()
                with self.assertRaises(publisher.PublishError):
                    self.run_publish(**case)
                self.assertEqual(self.api.writes, [])

    def test_changed_repository_or_pair_binding_stops_before_writes(self):
        self.api.repo_id = 101
        with self.assertRaises(publisher.PublishError):
            self.run_publish()
        self.assertEqual(self.api.writes, [])
        self.api = FakeGitHub()
        self.squash['final_head_sha'] = 'b' * 40
        self.squash_bytes = receipt.encode_receipt(self.squash)
        with self.assertRaises(publisher.PublishError):
            self.run_publish()
        self.assertEqual(self.api.writes, [])

    def test_existing_conflicting_draft_is_checked_before_any_tag_write(self):
        self.api.releases_by_id[7] = {'id': 7, 'tag_name': 'v1.2.3', 'name': 'v1.2.3',
                                      'body': 'wrong', 'draft': True, 'prerelease': False}
        self.api.release_assets[7] = []
        with self.assertRaises(publisher.PublishError):
            self.run_publish()
        self.assertEqual(self.api.writes, [])

    def test_lost_guard_or_changed_pair_blocks_first_write(self):
        calls = []
        @contextlib.contextmanager
        def losing_guard():
            def confirm():
                calls.append(1)
                return len(calls) <= 2
            yield confirm
        with self.assertRaises(publisher.PublishError):
            self.run_publish(writer_guard=losing_guard)
        self.assertEqual(self.api.writes, [])

        calls.clear()
        def stale_pair(*args):
            calls.append(1)
            return self.verified(*args) if len(calls) == 1 else None
        with self.assertRaises(publisher.PublishError):
            self.run_publish(pair_verifier=stale_pair)
        self.assertEqual(self.api.writes, [])

    def test_lost_upload_response_requires_retry_from_readback(self):
        self.api.uncertain = 'upload-asset'
        with self.assertRaises(publisher.WriteUncertain):
            self.run_publish()
        self.assertEqual(len(self.api.release_assets[7]), 1)
        self.api.writes.clear()
        self.run_publish()
        self.assertEqual(self.api.writes, ['upload-asset', 'publish'])
        self.assertEqual(len(self.api.release_assets[7]), 2)

    def test_uncertain_ref_write_stays_prepared_until_external_reconciliation(self):
        self.api.uncertain = 'create-tag-ref'
        with self.assertRaises(publisher.WriteUncertain):
            self.run_publish()
        record = self.witness.read('100:v1.2.3')
        self.assertEqual(record['phase'], 'prepared')
        self.api.writes.clear()
        with self.assertRaises(publisher.PublishError):
            self.run_publish()
        self.assertEqual(self.api.writes, [])
        # Test double models a separately reviewed resolution, not real recovery.
        self.assertTrue(self.witness.seal('100:v1.2.3', record))
        self.run_publish()
        self.assertNotIn('create-tag-ref', self.api.writes)

    def test_unknown_draft_after_lost_create_response_requires_reconciliation(self):
        self.api.uncertain = 'create-draft'
        with self.assertRaises(publisher.WriteUncertain):
            self.run_publish()
        self.assertIsNone(self.release_witness.read('100:v1.2.3'))
        self.api.writes.clear()
        with self.assertRaises(publisher.PublishError):
            self.run_publish()
        self.assertEqual(self.api.writes, [])

    def test_witnessed_release_missing_or_replaced_blocks_without_writes(self):
        self.run_publish()
        self.api.writes.clear()
        original = self.api.releases_by_id.pop(7)
        with self.assertRaises(publisher.PublishError):
            self.run_publish()
        self.assertEqual(self.api.writes, [])
        replacement = dict(original, id=8)
        self.api.releases_by_id[8] = replacement
        self.api.release_assets[8] = copy.deepcopy(self.api.release_assets[7])
        with self.assertRaises(publisher.PublishError):
            self.run_publish()
        self.assertEqual(self.api.writes, [])

    def test_release_witness_drift_at_publish_blocks_write(self):
        def authorize(effect, _pair):
            if effect == 'publish':
                self.release_witness.values['100:v1.2.3']['release_id'] = 8
            return True
        with self.assertRaises(publisher.PublishError):
            self.run_publish(authorize=authorize)
        self.assertNotIn('publish', self.api.writes)

    def test_tag_authority_drift_during_authorization_blocks_each_effect(self):
        prior_writes = {
            'create-tag-object': [],
            'reserve-tag-object': ['create-tag-object'],
            'create-tag-ref': ['create-tag-object'],
            'seal-tag-object': ['create-tag-object', 'create-tag-ref'],
            'create-draft': ['create-tag-object', 'create-tag-ref'],
            'reserve-release-id': ['create-tag-object', 'create-tag-ref', 'create-draft'],
            'upload-asset': ['create-tag-object', 'create-tag-ref', 'create-draft'],
            'publish': ['create-tag-object', 'create-tag-ref', 'create-draft',
                        'upload-asset', 'upload-asset'],
        }
        key = '100:v1.2.3'
        for target, expected in prior_writes.items():
            with self.subTest(effect=target):
                self.setUp()
                def authorize(effect, _pair):
                    if effect == target:
                        record = self.witness.values.get(key)
                        if record is None:
                            self.witness.values[key] = {'sha': '9' * 40, 'message': 'unexpected', 'phase': 'sealed'}
                        else:
                            record['sha'] = '9' * 40
                    return True
                with self.assertRaises(publisher.PublishError):
                    self.run_publish(authorize=authorize)
                self.assertEqual(self.api.writes, expected)

    def test_absent_release_witness_drift_stops_before_tag_write(self):
        def authorize(effect, _pair):
            if effect == 'create-tag-object':
                self.release_witness.values['100:v1.2.3'] = {'release_id': 8}
            return True
        with self.assertRaises(publisher.PublishError):
            self.run_publish(authorize=authorize)
        self.assertEqual(self.api.writes, [])

    def test_ref_drift_during_authorization_blocks_each_effect(self):
        prior_writes = {
            'create-tag-object': [],
            'reserve-tag-object': ['create-tag-object'],
            'create-tag-ref': ['create-tag-object'],
            'seal-tag-object': ['create-tag-object', 'create-tag-ref'],
            'create-draft': ['create-tag-object', 'create-tag-ref'],
            'reserve-release-id': ['create-tag-object', 'create-tag-ref', 'create-draft'],
            'upload-asset': ['create-tag-object', 'create-tag-ref', 'create-draft'],
            'publish': ['create-tag-object', 'create-tag-ref', 'create-draft',
                        'upload-asset', 'upload-asset'],
        }
        for target, expected in prior_writes.items():
            with self.subTest(effect=target):
                self.setUp()
                def authorize(effect, _pair):
                    if effect == target:
                        if target in ('create-tag-object', 'reserve-tag-object', 'create-tag-ref'):
                            self.api.refs['v1.2.3'] = {'ref': 'refs/tags/v1.2.3',
                                                      'object': {'type': 'tag', 'sha': '1' * 40}}
                        else:
                            self.api.refs.pop('v1.2.3')
                    return True
                with self.assertRaises(publisher.PublishError):
                    self.run_publish(authorize=authorize)
                self.assertEqual(self.api.writes, expected)

    def test_release_drift_during_authorization_blocks_effect(self):
        for target in ('create-tag-object', 'create-tag-ref', 'create-draft',
                       'reserve-release-id', 'upload-asset', 'publish'):
            with self.subTest(effect=target):
                self.setUp()
                def authorize(effect, _pair):
                    if effect == target:
                        if 7 not in self.api.releases_by_id:
                            self.api.releases_by_id[7] = {'id': 7, 'tag_name': 'v1.2.3', 'name': 'v1.2.3',
                                'body': self.notes, 'draft': True, 'prerelease': False}
                            self.api.release_assets[7] = []
                        else:
                            self.api.releases_by_id[7]['body'] = 'drifted notes'
                    return True
                with self.assertRaises(publisher.PublishError):
                    self.run_publish(authorize=authorize)
                corresponding_write = {'create-tag-object': 'create-tag-object',
                    'create-tag-ref': 'create-tag-ref', 'create-draft': 'create-draft',
                    'upload-asset': 'upload-asset', 'publish': 'publish'}.get(target)
                if corresponding_write is not None:
                    self.assertNotIn(corresponding_write, self.api.writes)
                if target == 'reserve-release-id':
                    self.assertIsNone(self.release_witness.read('100:v1.2.3'))

    def test_inventory_drift_during_authorization_blocks_upload_and_publish(self):
        for target in ('reserve-release-id', 'upload-asset', 'publish'):
            with self.subTest(effect=target):
                self.setUp()
                def authorize(effect, _pair):
                    if effect == target:
                        self.api.release_assets[7].append({'id': 99, 'name': 'unexpected',
                            'state': 'uploaded', 'size': 1, 'digest': 'sha256:' + '1' * 64})
                    return True
                with self.assertRaises(publisher.PublishError):
                    self.run_publish(authorize=authorize)
                self.assertNotIn('publish', self.api.writes)
                if target == 'upload-asset':
                    self.assertNotIn('upload-asset', self.api.writes)
                if target == 'reserve-release-id':
                    self.assertIsNone(self.release_witness.read('100:v1.2.3'))

    def test_release_drift_during_final_verification_cannot_report_success(self):
        def verify(_pair, _rid):
            self.api.releases_by_id[7]['body'] = 'drifted notes'
            return True
        with self.assertRaises(publisher.PublishError):
            self.run_publish(verify_publication=verify)
        self.assertIn('publish', self.api.writes)

    def test_revoked_authorization_during_final_verification_cannot_report_success(self):
        eligible = [True]
        def verify(_pair, _rid):
            eligible[0] = False
            return True
        with self.assertRaises(publisher.PublishError):
            self.run_publish(authorize=lambda _effect, _pair: eligible[0], verify_publication=verify)
        self.assertIn('publish', self.api.writes)

    def test_error_from_post_verification_authorization_is_redacted(self):
        verified = [False]
        def verify(_pair, _rid):
            verified[0] = True
            return True
        def authorize(_effect, _pair):
            if verified[0]:
                raise ValueError('synthetic-sensitive-callback-detail')
            return True
        with self.assertRaises(publisher.PublishError) as raised:
            self.run_publish(authorize=authorize, verify_publication=verify)
        rendered = ''.join(traceback.format_exception(type(raised.exception), raised.exception,
                                                       raised.exception.__traceback__))
        self.assertNotIn('synthetic-sensitive-callback-detail', rendered)
        self.assertIn('publish', self.api.writes)

    def test_publish_errors_from_controls_are_redacted_before_and_after_publish(self):
        for target in ('pair', 'authorize', 'verify', 'post-authorize'):
            with self.subTest(control=target):
                self.setUp()
                verified = [False]
                def fail():
                    raise publisher.PublishError('synthetic-sensitive-publish-error')
                def pair(candidate, squash, assets):
                    return fail() if target == 'pair' else self.verified(candidate, squash, assets)
                def authorize(_effect, _pair):
                    if target == 'authorize' or (target == 'post-authorize' and verified[0]):
                        return fail()
                    return True
                def verify(_pair, _rid):
                    if target == 'verify':
                        return fail()
                    verified[0] = True
                    return True
                with self.assertRaises(publisher.PublishError) as raised:
                    self.run_publish(pair_verifier=pair, authorize=authorize, verify_publication=verify)
                rendered = ''.join(traceback.format_exception(type(raised.exception), raised.exception,
                                                               raised.exception.__traceback__))
                self.assertNotIn('synthetic-sensitive-publish-error', rendered)
                self.assertNotIn('synthetic-sensitive-publish-error', str(raised.exception))
                self.assertIsNone(raised.exception.__context__)
                self.assertIsNone(raised.exception.__cause__)
                self.assertEqual('publish' in self.api.writes, target in ('verify', 'post-authorize'))

    def test_write_uncertain_type_and_redaction_are_preserved(self):
        def authorize(_effect, _pair):
            raise publisher.WriteUncertain('synthetic-sensitive-uncertain-error')
        with self.assertRaises(publisher.WriteUncertain) as raised:
            self.run_publish(authorize=authorize)
        rendered = ''.join(traceback.format_exception(type(raised.exception), raised.exception,
                                                       raised.exception.__traceback__))
        self.assertNotIn('synthetic-sensitive-uncertain-error', rendered)
        self.assertNotIn('synthetic-sensitive-uncertain-error', str(raised.exception))
        self.assertIsNone(raised.exception.__context__)
        self.assertIsNone(raised.exception.__cause__)

    def test_external_guard_witness_and_pair_errors_are_redacted(self):
        for target in ('guard-factory', 'guard-enter', 'guard-confirm', 'guard-exit',
                       'tag-read', 'tag-reserve', 'tag-seal', 'release-read', 'release-reserve',
                       'pair-field'):
            for error_type in (publisher.PublishError, publisher.WriteUncertain):
                with self.subTest(target=target, error_type=error_type.__name__):
                    self.setUp()
                    def fail(*_args):
                        raise error_type('synthetic-sensitive-external-control')
                    class Guard:
                        def __enter__(self):
                            if target == 'guard-enter':
                                return fail()
                            return fail if target == 'guard-confirm' else lambda: True
                        def __exit__(self, *_args):
                            if target == 'guard-exit':
                                return fail()
                            return False
                    class Pair:
                        @property
                        def candidate_receipt(self):
                            return fail()
                    overrides = {'writer_guard': fail if target == 'guard-factory' else Guard}
                    if target == 'pair-field':
                        overrides['pair_verifier'] = lambda *_args: Pair()
                    for prefix, witness in (('tag', self.witness), ('release', self.release_witness)):
                        for method in ('read', 'reserve', 'seal'):
                            if target == prefix + '-' + method:
                                setattr(witness, method, fail)
                    with self.assertRaises(error_type) as raised:
                        self.run_publish(**overrides)
                    rendered = ''.join(traceback.format_exception(type(raised.exception), raised.exception,
                                                                   raised.exception.__traceback__))
                    self.assertNotIn('synthetic-sensitive-external-control', rendered)
                    self.assertNotIn('synthetic-sensitive-external-control', str(raised.exception))

    def test_witness_interface_lookup_error_is_redacted(self):
        class BadWitness:
            @property
            def read(self):
                raise publisher.PublishError('synthetic-sensitive-interface')
        with self.assertRaises(publisher.PublishError) as raised:
            self.run_publish(tag_witness=BadWitness())
        self.assertNotIn('synthetic-sensitive-interface', str(raised.exception))
        self.assertIsNone(raised.exception.__context__)
        self.assertEqual(self.api.writes, [])

    def test_guard_cannot_suppress_body_errors(self):
        for uncertain in (False, True):
            with self.subTest(uncertain=uncertain):
                self.setUp()
                seen = []
                class Guard:
                    def __enter__(self):
                        return lambda: True
                    def __exit__(self, error_type, error, _tb):
                        seen.append((error_type, error))
                        return True
                if uncertain:
                    self.api.uncertain = 'upload-asset'
                    expected = publisher.WriteUncertain
                    options = {}
                else:
                    expected = publisher.PublishError
                    options = {'authorize': lambda _effect, _pair: False}
                with self.assertRaises(expected):
                    self.run_publish(writer_guard=Guard, **options)
                self.assertIs(seen[0][0], expected)
                self.assertIsInstance(seen[0][1], expected)

    def test_guard_exit_error_does_not_mask_uncertain_write(self):
        self.api.uncertain = 'upload-asset'
        class Guard:
            def __enter__(self):
                return lambda: True
            def __exit__(self, _error_type, _error, _tb):
                raise publisher.PublishError('synthetic-sensitive-cleanup-error')
        with self.assertRaises(publisher.WriteUncertain) as raised:
            self.run_publish(writer_guard=Guard)
        rendered = ''.join(traceback.format_exception(type(raised.exception), raised.exception,
                                                       raised.exception.__traceback__))
        self.assertNotIn('synthetic-sensitive-cleanup-error', rendered)
        self.assertNotIn('synthetic-sensitive-cleanup-error', str(raised.exception))
        self.assertIn('upload-asset', self.api.writes)

    def test_invalidated_pair_during_final_verification_cannot_report_success(self):
        valid = [True]
        def verify(_pair, _rid):
            valid[0] = False
            return True
        def pair(candidate, squash, assets):
            return self.verified(candidate, squash, assets) if valid[0] else None
        with self.assertRaises(publisher.PublishError):
            self.run_publish(pair_verifier=pair, verify_publication=verify)
        self.assertIn('publish', self.api.writes)

    def test_pair_mutated_by_final_verifier_cannot_report_success(self):
        def verify(pair, _rid):
            pair.release_notes_digest = 'sha256:' + '0' * 64
            return True
        with self.assertRaises(publisher.PublishError):
            self.run_publish(verify_publication=verify)
        self.assertIn('publish', self.api.writes)

    def test_pair_notes_digest_must_match_the_reviewed_receipt(self):
        def pair(candidate, squash, assets):
            result = self.verified(candidate, squash, assets)
            result.release_notes_digest = 'sha256:' + '0' * 64
            return result
        with self.assertRaises(publisher.PublishError):
            self.run_publish(pair_verifier=pair)
        self.assertEqual(self.api.writes, [])

    def test_authorization_cannot_mutate_checked_pair(self):
        for target in ('create-tag-ref', 'verify-publication'):
            with self.subTest(effect=target):
                self.setUp()
                def authorize(effect, pair):
                    if effect == target:
                        pair.release_notes_digest = 'sha256:' + '0' * 64
                    return True
                with self.assertRaises(publisher.PublishError):
                    self.run_publish(authorize=authorize)
                if target == 'create-tag-ref':
                    self.assertNotIn('create-tag-ref', self.api.writes)
                else:
                    self.assertIn('publish', self.api.writes)

    def test_release_witness_bool_id_is_not_equal_to_integer_id(self):
        with self.assertRaises(publisher.PublishError):
            self.run_publish(authorize=lambda effect, _pair: effect != 'publish')
        self.api.releases_by_id[1] = self.api.releases_by_id.pop(7)
        self.api.releases_by_id[1]['id'] = 1
        self.api.release_assets[1] = self.api.release_assets.pop(7)
        self.release_witness.values['100:v1.2.3']['release_id'] = 1
        self.api.writes.clear()
        def authorize(effect, _pair):
            if effect == 'publish':
                self.release_witness.values['100:v1.2.3']['release_id'] = True
            return True
        with self.assertRaises(publisher.PublishError):
            self.run_publish(authorize=authorize)
        self.assertEqual(self.api.writes, [])
        self.assertTrue(self.api.releases_by_id[1]['draft'])

    def test_release_detail_bool_id_is_not_equal_to_listed_integer_id(self):
        self.api.releases_by_id[1] = {'id': 1, 'tag_name': 'v1.2.3', 'name': 'v1.2.3',
                                      'body': self.notes, 'draft': True, 'prerelease': False}
        self.api.release = lambda _rid: dict(self.api.releases_by_id[1], id=True)
        with self.assertRaises(publisher.PublishError):
            publisher._release(self.api, 'v1.2.3', self.notes)

    def test_witness_drift_during_final_verification_cannot_report_success(self):
        def verify(_pair, _rid):
            self.witness.values['100:v1.2.3']['phase'] = 'prepared'
            return True
        with self.assertRaises(publisher.PublishError):
            self.run_publish(verify_publication=verify)
        self.assertIn('publish', self.api.writes)

    def test_mutable_witness_reads_do_not_alias_frozen_retry_state(self):
        class AliasWitness(FakeWitness):
            def read(self, identity):
                return self.values.get(identity)

        for changed in ('tag', 'release'):
            with self.subTest(witness=changed):
                self.setUp()
                self.witness, self.release_witness = AliasWitness(), AliasWitness()
                with self.assertRaises(publisher.PublishError):
                    self.run_publish(authorize=lambda effect, _pair: effect != 'publish')
                self.api.writes.clear()
                def authorize(effect, _pair):
                    if effect == 'publish':
                        if changed == 'tag':
                            self.witness.values['100:v1.2.3']['phase'] = 'prepared'
                        else:
                            self.release_witness.values['100:v1.2.3']['release_id'] = 8
                    return True
                with self.assertRaises(publisher.PublishError):
                    self.run_publish(authorize=authorize)
                self.assertEqual(self.api.writes, [])
                self.assertTrue(self.api.releases_by_id[7]['draft'])

    def test_reviewed_tagger_is_snapshotted_before_callbacks(self):
        tagger = {'name': 'Fixture', 'email': 'fixture@example.invalid', 'date': '2026-01-01T00:00:00Z'}
        def authorize(effect, _pair):
            if effect == 'create-tag-ref':
                tagger['name'] = 'Changed externally'
            return True
        self.run_publish(tagger=tagger, authorize=authorize)
        self.assertEqual(self.api.tags['1' * 40]['tagger']['name'], 'Fixture')

    def test_lost_publication_response_requires_readback_without_duplicate_write(self):
        self.api.uncertain = 'publish'
        with self.assertRaises(publisher.WriteUncertain):
            self.run_publish()
        self.assertFalse(self.api.releases_by_id[7]['draft'])
        self.api.writes.clear()
        self.run_publish()
        self.assertEqual(self.api.writes, [])

    def test_conflicting_tag_never_publishes(self):
        self.run_publish()
        self.api.writes.clear()
        self.api.tags['1' * 40]['object']['sha'] = '9' * 40
        with self.assertRaises(publisher.PublishError):
            self.run_publish()
        self.assertEqual(self.api.writes, [])

    def test_unwitnessed_or_replaced_annotated_object_is_rejected(self):
        self.run_publish()
        original = self.api.tags['1' * 40]
        replacement = copy.deepcopy(original)
        replacement['sha'] = '2' * 40
        replacement['tagger']['name'] = 'Different tagger'
        self.api.tags['2' * 40] = replacement
        self.api.refs['v1.2.3']['object']['sha'] = '2' * 40
        self.api.writes.clear()
        with self.assertRaises(publisher.PublishError):
            self.run_publish()
        self.assertEqual(self.api.writes, [])
        self.api.refs['v1.2.3']['object']['sha'] = '1' * 40
        self.witness.values.clear()
        with self.assertRaises(publisher.PublishError):
            self.run_publish()
        self.assertEqual(self.api.writes, [])

    def test_frozen_version_rejects_changed_inventory_even_if_tag_is_removed(self):
        self.run_publish()
        self.api.refs.clear()
        self.api.releases_by_id.clear()
        self.api.writes.clear()
        self.asset_bytes['a.tar.gz'] = b'changed'
        self.squash['asset_inventory'][0]['size'] = len(b'changed')
        self.squash['asset_inventory'][0]['sha256'] = hashlib.sha256(b'changed').hexdigest()
        self.squash['inventory_digest'] = receipt.inventory_digest(self.squash['asset_inventory'])
        self.squash_bytes = receipt.encode_receipt(self.squash)
        with self.assertRaises(publisher.PublishError):
            self.run_publish()
        self.assertEqual(self.api.writes, [])

    def test_previously_sealed_tag_missing_is_not_recreated(self):
        self.run_publish()
        self.api.refs.clear()
        self.api.releases_by_id.clear()
        self.api.writes.clear()
        with self.assertRaises(publisher.PublishError):
            self.run_publish()
        self.assertEqual(self.api.writes, [])

    def test_unexpected_asset_never_publishes(self):
        self.api = FakeGitHub()
        self.witness = FakeWitness()
        self.release_witness = FakeWitness()
        with self.assertRaises(publisher.PublishError):
            self.run_publish(authorize=lambda effect, _pair: effect != 'upload-asset')
        self.api.release_assets[7].append({'id': 10, 'name': 'unexpected', 'state': 'uploaded',
                                            'size': 1, 'digest': 'sha256:' + '1' * 64})
        self.api.writes.clear()
        with self.assertRaises(publisher.PublishError):
            self.run_publish()
        self.assertEqual(self.api.writes, [])

    def test_no_publish_after_live_authorization_revoked(self):
        with self.assertRaises(publisher.PublishError):
            self.run_publish(authorize=lambda effect, _pair: effect != 'publish')
        self.assertNotIn('publish', self.api.writes)
        self.assertTrue(self.api.releases_by_id[7]['draft'])

    def test_nonimmutable_or_unverified_publication_cannot_succeed(self):
        with self.assertRaises(publisher.PublishError):
            self.run_publish(verify_publication=lambda _pair, _rid: False)
        self.assertIn('publish', self.api.writes)
        self.api.releases_by_id[7]['immutable'] = False
        self.api.writes.clear()
        with self.assertRaises(publisher.PublishError):
            self.run_publish()
        self.assertEqual(self.api.writes, [])


class ClientTests(unittest.TestCase):
    def test_client_disables_ambient_proxies(self):
        with mock.patch.dict(os.environ, {'HTTPS_PROXY': 'http://untrusted.invalid:8080'}):
            with mock.patch.object(publisher.request, 'build_opener') as build:
                publisher.GitHubReleaseClient('owner', 'repo', 'fake-token', repository_id=100)
        handlers = build.call_args.args
        self.assertIsInstance(handlers[0], publisher.request.ProxyHandler)
        self.assertEqual(handlers[0].proxies, {})
        self.assertIsInstance(handlers[1], publisher._NoRedirect)

    def test_short_page_next_link_is_followed_and_terminal_probe_is_required(self):
        client = publisher.GitHubReleaseClient('owner', 'repo', 'fake-token', repository_id=100)
        path = 'https://api.github.com/repos/owner/repo/releases'
        pages = [([{'id': 1}], f'<{path}?page=2&per_page=100>; rel="next"'),
                 ([{'id': 2}], None), ([], None)]
        with mock.patch.object(client, '_call', side_effect=pages) as call:
            self.assertEqual(client.releases(), [{'id': 1}, {'id': 2}])
            self.assertEqual(call.call_count, 3)

    def test_numeric_repository_links_and_empty_final_page(self):
        client = publisher.GitHubReleaseClient('owner', 'repo', 'fake-token', repository_id=100)
        path = 'https://api.github.com/repositories/100/releases'
        url = lambda page: f'<{path}?per_page=100&page={page}>'
        pages = [([{'id': 1}], f'{url(2)}; rel="next", {url(2)}; rel="last"'),
                 ([{'id': 2}], f'{url(1)}; rel="prev", {url(1)}; rel="first"'),
                 ([], f'{url(2)}; rel="prev", {url(2)}; rel="last", {url(1)}; rel="first"')]
        with mock.patch.object(client, '_call', side_effect=pages):
            self.assertEqual(client.releases(), [{'id': 1}, {'id': 2}])

    def test_pagination_rejects_foreign_duplicate_and_missing_links(self):
        client = publisher.GitHubReleaseClient('owner', 'repo', 'fake-token', repository_id=100)
        good = 'https://api.github.com/repos/owner/repo/releases?page=2&per_page=100'
        cases = [
            [([{'id': 1}], '<https://evil.invalid/repos/owner/repo/releases?page=2&per_page=100>; rel="next"')],
            [([{'id': 1}], '<https://api.github.com/repositories/101/releases?page=2&per_page=100>; rel="next"')],
            [([{'id': 1}], f'<{good}>; rel="next", <{good}>; rel="next"')],
            [([{'id': 1}], f'<{good}>; rel="next"'), ([{'id': 1}], None)],
            [([{'id': 1}], None), ([{'id': 2}], None)],
        ]
        for pages in cases:
            with self.subTest(pages=pages), mock.patch.object(client, '_call', side_effect=pages):
                with self.assertRaises(publisher.PublishError):
                    client.releases()

    def test_upload_uses_fixed_origin_and_never_a_server_url(self):
        class Response:
            status = 201
            def __enter__(self):
                return self
            def __exit__(self, *_):
                return False
            def read(self, _limit):
                return b'{"id":1}'
        class Opener:
            def open(self, req, timeout):
                self.req = req
                return Response()
        opener = Opener()
        with mock.patch.object(publisher.request, 'build_opener', return_value=opener):
            client = publisher.GitHubReleaseClient('owner', 'repo', 'fake-token', repository_id=100)
        client.upload_asset(7, 'archive.zip', b'bytes')
        self.assertEqual(opener.req.full_url,
                         'https://uploads.github.com/repos/owner/repo/releases/7/assets?name=archive.zip')
        with self.assertRaises(publisher.PublishError):
            client.upload_asset(7, '../escape', b'bytes')
        with self.assertRaises(publisher.PublishError):
            client.ref('../../other')

    def test_redirect_and_incomplete_write_are_uncertain_and_not_followed(self):
        class Opener:
            def open(self, req, timeout):
                raise error.HTTPError(req.full_url, 302, 'redirect', {}, io.BytesIO())
        with mock.patch.object(publisher.request, 'build_opener', return_value=Opener()):
            client = publisher.GitHubReleaseClient('owner', 'repo', 'fake-token', repository_id=100)
        with self.assertRaises(publisher.WriteUncertain):
            client.upload_asset(7, 'archive.zip', b'bytes')


if __name__ == '__main__':
    unittest.main()
