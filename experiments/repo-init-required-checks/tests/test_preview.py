import importlib.util
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

PATH = Path(__file__).resolve().parents[1] / 'preview.py'
spec = importlib.util.spec_from_file_location('required_check_preview', PATH)
preview = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preview)
SHA = 'a' * 40
OTHER_SHA = 'b' * 40
REPO = {'id': 7, 'full_name': 'owner/repo', 'default_branch': 'main'}
BRANCH = {'name': 'main', 'commit': {'sha': SHA}}


def default_responses():
    p = 'repos/owner/repo'
    return {
        p: REPO,
        p + '/branches/main': BRANCH,
        p + '/branches/main/protection': {'required_status_checks': {'strict': False, 'contexts': ['old'],
                                                                      'checks': [{'context': 'old', 'app_id': 123}]}},
        p + '/rules/branches/main?per_page=100': [[]],
        p + '/rulesets?includes_parents=true&per_page=100': [[]],
        p + '/commits/' + SHA + '/check-suites?per_page=100': [{'total_count': 1, 'check_suites': [{'id': 10, 'head_sha': SHA}]}],
        p + '/check-suites/10/check-runs?filter=all&per_page=100': [{'total_count': 1, 'check_runs': [
            {'id': 20, 'head_sha': SHA, 'name': 'old', 'app': {'id': 123}, 'status': 'completed', 'conclusion': 'success'}]}],
        p + '/commits/' + SHA + '/statuses?per_page=100': [[]],
    }


class FakeReader:
    def __init__(self, overrides=None):
        self.values = default_responses()
        self.values.update(overrides or {})
        self.calls = []
        self.counts = {}

    def _value(self, path):
        self.calls.append(path)
        self.counts[path] = self.counts.get(path, 0) + 1
        if path not in self.values:
            raise AssertionError('unexpected endpoint: ' + path)
        value = self.values[path]
        if isinstance(value, Exception):
            raise value
        if callable(value):
            return value(self.counts[path])
        return value

    def one(self, path):
        return self._value(path)

    def pages(self, path):
        return self._value(path)


class InventoryTests(unittest.TestCase):
    def test_green_checks_cannot_authorize_cutover(self):
        reader = FakeReader()
        result = preview.collect(reader, 'owner/repo', 7, 'main')
        self.assertEqual(result['status'], 'BLOCKED')
        self.assertEqual(result['repository']['id'], 7)
        self.assertEqual(result['observed_sha'], SHA)
        self.assertEqual(result['classic']['checks'], [{'context': 'old', 'app_id': 123}])
        self.assertEqual(result['checks_at_branch_tip']['check_runs'][0]['app_id'], 123)
        self.assertTrue(any('authorization' in item for item in result['blockers']))
        self.assertTrue(any('Protected-event' in item for item in result['blockers']))
        self.assertTrue(all(path.startswith('repos/owner/repo') for path in reader.calls))

    def test_unavailable_classic_rule_never_means_no_requirements(self):
        reader = FakeReader({'repos/owner/repo/branches/main/protection': preview.Unavailable('404')})
        result = preview.collect(reader, 'owner/repo', 7, 'main')
        self.assertIsNone(result['classic'])
        self.assertTrue(any('classic protection unavailable' in item for item in result['blockers']))
        self.assertEqual(result['status'], 'BLOCKED')

    def test_unreadable_inherited_rules_do_not_look_empty(self):
        reader = FakeReader({'repos/owner/repo/rulesets?includes_parents=true&per_page=100': preview.Unavailable('403')})
        result = preview.collect(reader, 'owner/repo', 7, 'main')
        self.assertIsNone(result['rulesets'])
        self.assertTrue(any('inherited rulesets unavailable' in item for item in result['blockers']))

    def test_nonatomic_target_recheck_detects_branch_drift(self):
        reader = FakeReader({'repos/owner/repo/branches/main': lambda count:
                             BRANCH if count == 1 else {'name': 'main', 'commit': {'sha': OTHER_SHA}}})
        result = preview.collect(reader, 'owner/repo', 7, 'main')
        self.assertTrue(any('changed during non-atomic reads' in item for item in result['blockers']))
        self.assertEqual(result['status'], 'BLOCKED')

    def test_numeric_repo_mismatch_and_changed_default_branch_block(self):
        reader = FakeReader({'repos/owner/repo': lambda count:
                             REPO if count == 1 else {'id': 7, 'full_name': 'owner/repo', 'default_branch': 'other'}})
        self.assertTrue(any('changed during non-atomic reads' in x for x in preview.collect(reader, 'owner/repo', 7, 'main')['blockers']))
        mismatch = preview.collect(FakeReader(), 'owner/repo', 8, 'main')
        self.assertIsNone(mismatch['repository'])
        self.assertEqual(mismatch['status'], 'BLOCKED')
        reader = FakeReader()
        preview.collect(reader, 'owner/repo', 8, 'main')
        self.assertEqual(reader.calls, ['repos/owner/repo'])

    def test_same_name_check_and_status_is_reported_as_ambiguous(self):
        status_path = 'repos/owner/repo/commits/' + SHA + '/statuses?per_page=100'
        reader = FakeReader({status_path: [[{'id': 30, 'context': 'old', 'state': 'success', 'creator': {'id': 3, 'type': 'User'}}]]})
        result = preview.collect(reader, 'owner/repo', 7, 'main')
        self.assertEqual(result['checks_at_branch_tip']['cross_type_collisions'], ['old'])
        self.assertTrue(any('Duplicate or same-name' in item for item in result['blockers']))

    def test_repeated_check_name_even_from_different_apps_is_blocked(self):
        path = 'repos/owner/repo/check-suites/10/check-runs?filter=all&per_page=100'
        rows = [{'id': 20, 'head_sha': SHA, 'name': 'old', 'app': {'id': 123}, 'status': 'completed', 'conclusion': 'success'},
                {'id': 21, 'head_sha': SHA, 'name': 'old', 'app': {'id': 999}, 'status': 'completed', 'conclusion': 'success'}]
        result = preview.collect(FakeReader({path: [{'total_count': 2, 'check_runs': rows}]}), 'owner/repo', 7, 'main')
        self.assertEqual(result['checks_at_branch_tip']['repeated_check_names'], ['old'])
        self.assertTrue(any('Duplicate or same-name' in item for item in result['blockers']))

    def test_incomplete_count_and_changed_count_fail_closed(self):
        path = 'repos/owner/repo/commits/' + SHA + '/check-suites?per_page=100'
        for pages in ([{'total_count': 2, 'check_suites': [{'id': 10, 'head_sha': SHA}]}],
                      [{'total_count': 1, 'check_suites': []}, {'total_count': 2, 'check_suites': []}]):
            with self.subTest(pages=pages):
                result = preview.collect(FakeReader({path: pages}), 'owner/repo', 7, 'main')
                self.assertIsNone(result['checks_at_branch_tip'])
                self.assertTrue(any('branch-tip checks and statuses unavailable' in x for x in result['blockers']))

    def test_foreign_sha_and_duplicate_suite_ids_block(self):
        path = 'repos/owner/repo/commits/' + SHA + '/check-suites?per_page=100'
        for rows in ([{'id': 10, 'head_sha': OTHER_SHA}], [{'id': 10, 'head_sha': SHA}, {'id': 10, 'head_sha': SHA}]):
            result = preview.collect(FakeReader({path: [{'total_count': len(rows), 'check_suites': rows}]}), 'owner/repo', 7, 'main')
            self.assertIsNone(result['checks_at_branch_tip'])

    def test_too_many_suites_fail_instead_of_silent_truncation(self):
        path = 'repos/owner/repo/commits/' + SHA + '/check-suites?per_page=100'
        rows = [{'id': x + 1, 'head_sha': SHA} for x in range(preview.MAX_SUITES + 1)]
        pages = [{'total_count': len(rows), 'check_suites': rows[:100]},
                 {'total_count': len(rows), 'check_suites': rows[100:200]},
                 {'total_count': len(rows), 'check_suites': rows[200:]}]
        result = preview.collect(FakeReader({path: pages}), 'owner/repo', 7, 'main')
        self.assertIsNone(result['checks_at_branch_tip'])

    def test_classic_mismatch_duplicate_and_malformed_app_ids_block(self):
        path = 'repos/owner/repo/branches/main/protection'
        variants = [
            {'strict': False, 'contexts': ['old'], 'checks': []},
            {'strict': False, 'contexts': ['old', 'old'], 'checks': [{'context': 'old', 'app_id': 123}]},
            {'strict': False, 'contexts': ['old'], 'checks': [{'context': 'old', 'app_id': True}]},
        ]
        for value in variants:
            result = preview.collect(FakeReader({path: {'required_status_checks': value}}), 'owner/repo', 7, 'main')
            self.assertIsNone(result['classic'])

    def test_inherited_effective_rule_is_attributed_not_dropped(self):
        path = 'repos/owner/repo/rules/branches/main?per_page=100'
        rules = [[{'type': 'required_status_checks', 'ruleset_id': 43, 'ruleset_source': 'parent',
                   'parameters': {'required_status_checks': [{'context': 'ci', 'integration_id': 123}]}}]]
        result = preview.collect(FakeReader({path: rules}), 'owner/repo', 7, 'main')
        self.assertEqual(result['effective_rules'][0]['checks'], [{'context': 'ci', 'app_id': 123}])
        self.assertEqual(result['effective_rules'][0]['ruleset_source'], 'parent')
        self.assertEqual(result['status'], 'BLOCKED')

    def test_malformed_effective_rule_or_app_id_is_not_silently_ignored(self):
        path = 'repos/owner/repo/rules/branches/main?per_page=100'
        bad = [[{'type': 'required_status_checks', 'ruleset_id': 43, 'ruleset_source': 'parent',
                 'parameters': {'required_status_checks': [{'context': 'ci', 'integration_id': True}]}}]]
        result = preview.collect(FakeReader({path: bad}), 'owner/repo', 7, 'main')
        self.assertIsNone(result['effective_rules'])

    def test_inputs_cannot_escape_api_namespace(self):
        for name, branch in [('owner/..', 'main'), ('owner/repo', '../main'), ('owner/repo', 'a..b'),
                             ('owner/repo', '-main'), ('owner/repo', 'main?x'), ('owner/repo', 'a\\b')]:
            with self.subTest(name=name, branch=branch):
                reader = FakeReader()
                with self.assertRaises(ValueError):
                    preview.collect(reader, name, 7, branch)
                self.assertFalse(reader.calls)

    def test_nested_branch_is_url_encoded(self):
        with self.assertRaisesRegex(AssertionError, 'unexpected endpoint: repos/owner/repo/branches/feature%2Ftopic'):
            preview.collect(FakeReader(), 'owner/repo', 7, 'feature/topic')


class GitHubReaderTests(unittest.TestCase):
    @patch.object(preview, '_run_bounded')
    def test_fixed_host_get_only_and_paginate(self, run):
        run.return_value = b'HTTP/2.0 200 OK\r\nContent-Type: application/json\r\n\r\n[]'
        self.assertEqual(preview.GitHubReader(7).pages('repos/owner/repo/rulesets?per_page=100'), [[]])
        command = run.call_args.args[0]
        self.assertEqual(command[:6], ['gh', 'api', '--hostname', 'github.com', '--method', 'GET'])
        self.assertIn('--include', command)
        self.assertNotIn('--paginate', command)
        self.assertEqual(command[-1], 'https://api.github.com/repos/owner/repo/rulesets?per_page=100&page=1')
        self.assertNotIn('POST', command)

    @patch.object(preview, '_run_bounded')
    def test_error_text_and_duplicate_json_are_not_exposed(self, run):
        run.side_effect = preview.Unavailable('synthetic-secret')
        with self.assertRaises(preview.Unavailable) as err:
            preview.GitHubReader(7).one('repos/owner/repo')
        self.assertNotIn('synthetic-secret', str(err.exception))
        run.side_effect = None
        run.return_value = b'{"id":1,"id":2}'
        with self.assertRaises(preview.Unavailable):
            preview.GitHubReader(7).one('repos/owner/repo')

    def test_child_output_is_bounded_while_reading(self):
        with patch.object(preview, 'MAX_BYTES', 100):
            self.assertEqual(preview._run_bounded([sys.executable, '-c', 'print("ok")']), b'ok\n')
            with self.assertRaises(preview.Unavailable):
                preview._run_bounded([sys.executable, '-c', 'print("x" * 100000)'])
            self.assertEqual(preview._run_bounded([sys.executable, '-c', 'print("ok")'], byte_limit=3), b'ok\n')
            with self.assertRaises(preview.Unavailable):
                preview._run_bounded([sys.executable, '-c', 'print("ok")'], byte_limit=2)

    def test_stalled_child_is_terminated(self):
        with patch.object(preview, 'MAX_SECONDS', 0.05):
            with self.assertRaises(preview.Unavailable):
                preview._run_bounded([sys.executable, '-c', 'import time; time.sleep(5)'])

    def test_path_must_be_repository_get_endpoint(self):
        with self.assertRaises(preview.Unavailable):
            preview.GitHubReader(7).one('https://example.com/repos/owner/repo')

    @patch.object(preview, '_run_bounded')
    def test_pagination_is_explicit_and_accepts_numeric_repository_canonicalization(self, run):
        first = (b'HTTP/2.0 200 OK\r\nLink: <https://api.github.com/repositories/7/rulesets?per_page=100&page=2>; rel="next"\r\n\r\n[1]')
        second = (b'HTTP/2.0 200 OK\r\nLink: <https://api.github.com/repositories/7/rulesets?per_page=100&page=1>; rel="prev"\r\n\r\n[2]')
        run.side_effect = [first, second]
        result = preview.GitHubReader(7).pages('repos/owner/repo/rulesets?per_page=100')
        self.assertEqual(result, [[1], [2]])
        commands = [call.args[0] for call in run.call_args_list]
        self.assertTrue(all('--paginate' not in command for command in commands))
        self.assertTrue(commands[0][-1].endswith('&page=1'))
        self.assertTrue(commands[1][-1].endswith('&page=2'))

    @patch.object(preview, '_run_bounded')
    def test_foreign_ambiguous_and_skipped_next_links_fail_before_fetch(self, run):
        cases = [
            'https://evil.invalid/repositories/7/rulesets?per_page=100&page=2',
            'https://api.github.com/repositories/8/rulesets?per_page=100&page=2',
            'https://api.github.com/repositories/7/other?per_page=100&page=2',
            'https://api.github.com/repositories/7/rulesets?per_page=100&page=3',
            'https://api.github.com/repositories/7/rulesets?per_page=100&page=2&extra=x',
        ]
        for link in cases:
            with self.subTest(link=link):
                run.reset_mock()
                run.return_value = ('HTTP/2.0 200 OK\r\nLink: <' + link + '>; rel="next"\r\n\r\n[]').encode()
                with self.assertRaises(preview.Unavailable):
                    preview.GitHubReader(7).pages('repos/owner/repo/rulesets?per_page=100')
                self.assertEqual(run.call_count, 1)

    @patch.object(preview, '_run_bounded')
    def test_last_without_next_and_malformed_link_fail_closed(self, run):
        for link in ('<https://api.github.com/repositories/7/rulesets?per_page=100&page=2>; rel="last"',
                     'malformed'):
            run.return_value = ('HTTP/2.0 200 OK\r\nLink: ' + link + '\r\n\r\n[]').encode()
            with self.assertRaises(preview.Unavailable):
                preview.GitHubReader(7).pages('repos/owner/repo/rulesets?per_page=100')

    @patch.object(preview, '_run_bounded')
    def test_exactly_full_terminal_array_without_link_is_ambiguous(self, run):
        header = b'HTTP/2.0 200 OK\r\nContent-Type: application/json\r\n\r\n'
        run.return_value = header + json.dumps(list(range(100))).encode()
        with self.assertRaises(preview.Unavailable):
            preview.GitHubReader(7).pages('repos/owner/repo/rulesets?per_page=100')
        run.return_value = header + json.dumps(list(range(99))).encode()
        self.assertEqual(len(preview.GitHubReader(7).pages('repos/owner/repo/rulesets?per_page=100')[0]), 99)

    @patch.object(preview, '_run_bounded')
    def test_global_deadline_prevents_any_further_request(self, run):
        reader = preview.GitHubReader(7)
        reader.deadline = 0
        with self.assertRaises(preview.Unavailable):
            reader.one('repos/owner/repo')
        run.assert_not_called()

    @patch.object(preview, '_run_bounded')
    def test_global_request_and_byte_caps_prevent_unbounded_collection(self, run):
        run.return_value = b'{"ok":1}'
        with patch.object(preview, 'MAX_REQUESTS', 1):
            reader = preview.GitHubReader(7)
            self.assertEqual(reader.one('repos/owner/repo'), {'ok': 1})
            with self.assertRaises(preview.Unavailable):
                reader.one('repos/owner/repo')
        with patch.object(preview, 'MAX_BYTES', 12):
            reader = preview.GitHubReader(7)
            self.assertEqual(reader.one('repos/owner/repo'), {'ok': 1})
            with self.assertRaises(preview.Unavailable):
                reader.one('repos/owner/repo')
            self.assertEqual(run.call_args.kwargs['byte_limit'], 4)


if __name__ == '__main__':
    unittest.main()
