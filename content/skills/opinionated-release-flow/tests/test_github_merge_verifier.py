import copy
from dataclasses import replace
import hashlib
from pathlib import Path
import sys
import traceback
import unittest
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets' / 'release'))
import github_attempt_reader
import github_merge_verifier as merge
import job_witness
import receipt
import release_pair
import test_github_attempt_reader as attempt_fixture
import test_release_pair as pair_fixture


class MergeTransport(attempt_fixture.Transport):
    def __init__(self, expected, pins, *, mutate=None):
        super().__init__(expected, state='in_progress')
        self.pins, self.mutate_merge, self.reads = pins, mutate, {}

    def open(self, req, timeout):
        parsed = urlsplit(req.full_url)
        path, query = parsed.path, parse_qs(parsed.query)
        prefix = '/repos/' + self.expected.repository
        pins = self.pins
        merge_path = path in (prefix + '/pulls/' + str(pins.pull_request),
                              prefix + '/commits/' + pins.squash_sha,
                              prefix + '/commits/' + pins.squash_sha + '/pulls',
                              prefix + '/git/ref/heads/main') or path.startswith(prefix + '/compare/')
        if not merge_path:
            return super().open(req, timeout)
        assert parsed.scheme == 'https' and parsed.netloc == 'api.github.com'
        assert req.get_header('Authorization') == 'Bearer ' + attempt_fixture.TOKEN
        self.requests.append((path, query))
        self.reads[path] = self.reads.get(path, 0) + 1
        repo = {'id': pins.repository_id, 'full_name': pins.repository}
        pull = {'id': pins.pull_request_id, 'number': pins.pull_request, 'state': 'closed',
                'merged': True, 'merge_commit_sha': pins.squash_sha, 'merged_at': '2026-01-01T00:00:00Z',
                'title': 'Release', 'body': 'Reviewed notes',
                'base': {'ref': 'main', 'repo': repo},
                'head': {'ref': 'release/v1.2.3', 'sha': pins.final_head_sha, 'repo': repo}}
        if path.endswith('/pulls/' + str(pins.pull_request)):
            value = pull
        elif path.endswith('/pulls'):
            pull.pop('merged')  # Actual commit-association objects omit this field.
            value = [pull] if query.get('page') == ['1'] else []
        elif path.endswith('/git/ref/heads/main'):
            value = {'ref': pins.base_ref, 'object': {'type': 'commit', 'sha': '3' * 40}}
        elif '/compare/' in path:
            base, head = path.rsplit('/', 1)[-1].split('...')
            value = {'base_commit': {'sha': base}, 'merge_base_commit': {'sha': base},
                     'status': 'identical' if base == head else 'ahead',
                     'ahead_by': 0 if base == head else 1, 'behind_by': 0,
                     'commits': []}  # A possibly truncated list is not used as proof.
        else:
            value = {'sha': pins.squash_sha, 'parents': [{'sha': '4' * 40}],
                     'commit': {'verification': {'verified': True}, 'message': 'synthetic squash'}}
        if self.mutate_merge:
            value = self.mutate_merge(path, query, copy.deepcopy(value), self)
        if isinstance(value, Exception):
            raise value
        return attempt_fixture.Response(value)


class GitHubMergeVerifierTests(unittest.TestCase):
    def setUp(self):
        case = pair_fixture.ReleasePairTests('test_different_candidate_inventory_is_allowed_and_stable_bytes_are_preserved')
        case.setUp()
        self.case = case
        self.candidate = receipt.encode_receipt(case.candidate)
        self.squash = receipt.encode_receipt(case.squash)
        self.pins = merge.MergePins('owner/repo', 100, 23, 501, 'refs/heads/main',
            'refs/heads/release/v1.2.3', 'a' * 40, 'f' * 40, 30, 1, '1' * 40, '2' * 40)
        self.expected = job_witness.ExpectedJob('owner/repo', 100, 43,
            'owner/repo/.github/workflows/build.yml@refs/heads/main', 'c' * 40,
            'refs/heads/main', '2' * 40, 'push', 30, 1, 45, 46, 'build', 'stage')
        self.credential = github_attempt_reader.ReadCredential(attempt_fixture.TOKEN, 101, 102, 1000)
        self.calls = []

    def make(self, mutate=None, authority=None, expected=None, credential_check=None):
        expected = expected or self.expected
        transport = MergeTransport(expected, self.pins, mutate=mutate)
        reader = github_attempt_reader.GitHubAttemptReader(expected, hashlib.sha256(attempt_fixture.WORKFLOW).hexdigest(),
            self.credential, state='in_progress', clock=lambda: 100, transport=transport,
            verify_credential=credential_check or (lambda *_: True))
        def valid(*args):
            self.calls.append(args)
            return True
        return merge.GitHubMergeVerifier(self.pins, reader, verify_authority=authority or valid), transport

    def test_integrates_with_pair_and_checks_authority_twice(self):
        verifier, transport = self.make()
        result = self.case.run_pair(verify_merge=verifier)
        self.assertIsInstance(result, release_pair.VerifiedPair)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.calls[0][0:3], (self.pins, self.candidate, self.squash))
        self.assertEqual(self.calls[0][3], self.calls[1][3])
        association_pages = [q for path, q in transport.requests if path.endswith('/pulls')]
        self.assertEqual(association_pages, [{'per_page': ['100'], 'page': ['1']},
                                             {'per_page': ['100'], 'page': ['2']}] * 2)

    def test_reader_and_authority_are_required_and_event_pins_are_independent(self):
        verifier, _ = self.make()
        with self.assertRaises(merge.MergeDenied):
            merge.GitHubMergeVerifier(self.pins, verifier.reader, verify_authority=None)
        for field, value in (('push_run_id', 31), ('push_attempt', 2), ('push_before_sha', '5' * 40),
                             ('push_after_sha', '6' * 40), ('squash_sha', '7' * 40)):
            with self.subTest(field=field), self.assertRaises(merge.MergeDenied):
                changed = merge.GitHubMergeVerifier(replace(self.pins, **{field: value}), verifier.reader,
                                                   verify_authority=lambda *_: True)
                changed(self.case.policy, self.candidate, self.squash)
        with self.assertRaises(merge.MergeDenied):
            merge.GitHubMergeVerifier(replace(self.pins, push_before_sha=self.pins.squash_sha), verifier.reader,
                                      verify_authority=lambda *_: True)
        for event in ('workflow_run', 'workflow_dispatch'):
            other = replace(self.expected, event_name=event)
            with self.subTest(event=event), self.assertRaises(merge.MergeDenied):
                self.make(expected=other)

    def test_rejects_fork_retarget_wrong_head_and_ambiguous_pr_association(self):
        for fault in ('fork', 'retarget', 'head', 'pr_id', 'unmerged', 'ambiguous', 'missing', 'second_page'):
            def mutate(path, query, value, _):
                if '/pulls/' in path and type(value) is dict:
                    if fault == 'fork': value['head']['repo']['id'] = 101
                    if fault == 'retarget': value['base']['ref'] = 'other'
                    if fault == 'head': value['head']['sha'] = '8' * 40
                    if fault == 'pr_id': value['id'] = 502
                    if fault == 'unmerged': value['merged'] = False
                if path.endswith('/pulls'):
                    if fault == 'ambiguous' and value: value.append(dict(value[0], id=502, number=24))
                    if fault == 'missing': value = []
                    if fault == 'second_page' and query.get('page') == ['2']:
                        value = [{'id': 502, 'number': 24}]
                return value
            verifier, _ = self.make(mutate)
            with self.subTest(fault=fault), self.assertRaises(merge.MergeDenied):
                verifier(self.case.policy, self.candidate, self.squash)

    def test_squash_commit_and_ancestry_checks_fail_closed(self):
        for fault in ('unsigned', 'two-parents', 'wrong-commit', 'no-branch', 'before-diverged',
                      'after-diverged', 'tip-diverged', 'bad-count', 'wrong-base'):
            def mutate(path, query, value, _):
                if path.endswith('/commits/' + self.pins.squash_sha):
                    if fault == 'unsigned': value['commit']['verification']['verified'] = False
                    if fault == 'two-parents': value['parents'].append({'sha': '5' * 40})
                    if fault == 'wrong-commit': value['sha'] = '9' * 40
                if path.endswith('/git/ref/heads/main') and fault == 'no-branch': value['object']['type'] = 'tag'
                if '/compare/' in path:
                    base, head = path.rsplit('/', 1)[-1].split('...')
                    is_before = base == self.pins.push_before_sha
                    is_after = base == self.pins.squash_sha
                    is_tip = base == self.pins.push_after_sha
                    if ((fault == 'before-diverged' and is_before) or (fault == 'after-diverged' and is_after)
                            or (fault == 'tip-diverged' and is_tip)): value['status'] = 'diverged'
                    if fault == 'bad-count' and is_before: value['ahead_by'] = True
                    if fault == 'wrong-base' and is_before: value['merge_base_commit']['sha'] = '9' * 40
                return value
            verifier, _ = self.make(mutate)
            with self.subTest(fault=fault), self.assertRaises(merge.MergeDenied):
                verifier(self.case.policy, self.candidate, self.squash)

    def test_observation_and_authority_drift_deny(self):
        for fault in ('branch', 'pr', 'second_authority', 'mutating_authority'):
            calls = []
            def mutate(path, query, value, transport):
                if fault == 'branch' and path.endswith('/git/ref/heads/main') and transport.reads[path] == 2:
                    value['object']['sha'] = '4' * 40
                if fault == 'pr' and path.endswith('/pulls/23') and transport.reads[path] == 2:
                    value['body'] = 'changed after approval'
                return value
            def authority(*args):
                calls.append(1)
                if fault == 'mutating_authority': args[3]['pull']['body'] = 'mutated'
                return fault != 'second_authority' or len(calls) == 1
            verifier, _ = self.make(mutate, authority=authority)
            with self.subTest(fault=fault), self.assertRaises(merge.MergeDenied):
                verifier(self.case.policy, self.candidate, self.squash)

    def test_callback_exceptions_and_revoked_reader_are_redacted(self):
        def denied(*_):
            raise ValueError('synthetic-sensitive-token')
        verifier, _ = self.make(authority=denied)
        with self.assertRaises(merge.MergeDenied) as caught:
            verifier(self.case.policy, self.candidate, self.squash)
        error = caught.exception
        self.assertNotIn('synthetic-sensitive-token', ''.join(traceback.format_exception(type(error), error, error.__traceback__)))
        verifier, _ = self.make()
        verifier.reader._verify_credential = lambda *_: False
        with self.assertRaises(merge.MergeDenied):
            verifier(self.case.policy, self.candidate, self.squash)


if __name__ == '__main__':
    unittest.main()
