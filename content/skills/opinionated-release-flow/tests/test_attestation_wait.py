"""Visibility polling tests use synthetic data and do not qualify trust."""
import unittest
from unittest import mock

import test_github_publisher as fixture
import github_publisher as publisher


class VisibilityTests(unittest.TestCase):
    def setUp(self):
        self.client = publisher.GitHubReleaseClient('owner', 'repo', 'synthetic', repository_id=100)
        self.subject = '1' * 40
        self.empty = {'attestations': []}
        self.present = {'attestations': [{'bundle': 'synthetic'}]}
        self.deprecation = ('<https://docs.github.com/en/rest/about-the-rest-api/api-versions>; '
                            'rel="deprecation"; type="text/html"')

    def test_only_two_strict_empty_pages_are_pending(self):
        with mock.patch.object(self.client, '_call', side_effect=[(self.empty, self.deprecation),
                                                                  (self.empty, self.deprecation)]) as call:
            self.assertIs(self.client.release_attestation_visible(self.subject), False)
        self.assertEqual(call.call_count, 2)
        for index, item in enumerate(call.call_args_list, 1):
            self.assertEqual(item.args, ('GET', '/attestations/sha1:' + self.subject
                                         + '?per_page=100&predicate_type=release&page=' + str(index)))
            self.assertEqual(item.kwargs, {'with_headers': True, 'expected_status': 200,
                                           'fresh': True, 'strict_links': True})

    def test_nonempty_is_only_visibility_not_verification(self):
        with mock.patch.object(self.client, '_call', return_value=(self.present, None)) as call:
            self.assertIs(self.client.release_attestation_visible(self.subject), True)
        self.assertEqual(call.call_count, 1)

    def test_ambiguous_empty_or_error_never_becomes_pending(self):
        cases = [({'attestations': []}, '<https://evil.invalid/>; rel="next"'),
                 ({'attestations': [], 'extra': 1}, None), ({'attestations': None}, None),
                 ({'attestations': ['invalid']}, None)]
        for case in cases:
            with self.subTest(case=case), mock.patch.object(self.client, '_call', return_value=case):
                with self.assertRaises(publisher.PublishError):
                    self.client.release_attestation_visible(self.subject)
        with mock.patch.object(self.client, '_call', side_effect=[(self.empty, None), (self.present, None)]):
            with self.assertRaises(publisher.PublishError):
                self.client.release_attestation_visible(self.subject)
        with mock.patch.object(self.client, '_call', side_effect=publisher.PublishError('403')) as call:
            with self.assertRaises(publisher.PublishError):
                self.client.release_attestation_visible(self.subject)
            self.assertEqual(call.call_count, 1)

    def test_http_status_and_multiple_link_fields_deny(self):
        class Response:
            def __init__(self, status, links):
                self.status = status
                self.headers = mock.Mock()
                self.headers.get.return_value = links[0] if links else None
                self.headers.get_all.return_value = links
            def read(self, _): return b'{"attestations":[]}'
            def __enter__(self): return self
            def __exit__(self, *_): pass
        for response in (Response(201, []), Response(200, [self.deprecation, '<https://evil.invalid>; rel="next"'])):
            with self.subTest(status=response.status, links=response.headers.get_all.return_value):
                self.client._opener = mock.Mock()
                self.client._opener.open.return_value = response
                with self.assertRaises(publisher.PublishError):
                    self.client.release_attestation_visible(self.subject)
                req = self.client._opener.open.call_args.args[0]
                self.assertEqual(req.headers['Cache-control'], 'no-cache')

    def test_invalid_policy_and_untrusted_client_are_rejected_before_writes(self):
        for args in ((True, 1, 5), (0, 1, 5), (13, 1, 5), (2, 0, 5), (2, 1, 301)):
            with self.subTest(args=args), self.assertRaises(publisher.PublishError):
                publisher.AttestationWait(*args)
        f = fixture.PublishTests('runTest'); f.setUp()
        with self.assertRaises(publisher.PublishError):
            f.run_publish(attestation_wait=publisher.AttestationWait(2, 1, 10))
        self.assertEqual(f.api.writes, [])


class PublisherWaitTests(unittest.TestCase):
    def setUp(self):
        self.f = fixture.PublishTests('runTest'); self.f.setUp()
        self.fake = self.f.api
        self.client = publisher.GitHubReleaseClient('owner', 'repo', 'synthetic', repository_id=100)
        # Keep production visibility method; other calls use a synthetic transport.
        for name in ('repository', 'ref', 'tag_object', 'create_tag_object', 'create_tag_ref',
                     'releases', 'release', 'assets', 'create_draft', 'upload_asset', 'publish'):
            setattr(self.client, name, getattr(self.fake, name))
        self.f.api = self.client
        self.policy = publisher.AttestationWait(3, 1, 10)

    def test_waits_only_for_empty_then_verifies_once_without_republishing(self):
        responses = [({'attestations': []}, None), ({'attestations': []}, None),
                     ({'attestations': [{'bundle': 'x'}]}, None)]
        verifier = mock.Mock(return_value=True)
        phases = []
        with mock.patch.object(self.client, '_call', side_effect=responses) as calls, \
             mock.patch.object(publisher.time, 'monotonic', return_value=1), \
             mock.patch.object(publisher.time, 'sleep') as sleep:
            result = self.f.run_publish(attestation_wait=self.policy, verify_publication=verifier,
                                        authorize=lambda name, pair: phases.append(name) or True)
        self.assertEqual(result['source_sha'], self.f.squash['source_sha'])
        self.assertEqual(calls.call_count, 3)
        sleep.assert_called_once_with(1)
        verifier.assert_called_once()
        self.assertGreaterEqual(phases.count('verify-publication'), 4)
        self.assertEqual(self.fake.writes.count('publish'), 1)

    def test_exhausted_wait_denies_after_one_publish_and_retry_reads_back(self):
        verifier = mock.Mock(return_value=True)
        with mock.patch.object(self.client, '_call', return_value=({'attestations': []}, None)), \
             mock.patch.object(publisher.time, 'monotonic', return_value=1), \
             mock.patch.object(publisher.time, 'sleep'):
            with self.assertRaises(publisher.PublishError):
                self.f.run_publish(attestation_wait=self.policy, verify_publication=verifier)
        verifier.assert_not_called()
        self.assertEqual(self.fake.writes.count('publish'), 1)
        self.fake.writes.clear()
        with mock.patch.object(self.client, '_call', return_value=({'attestations': [{}]}, None)), \
             mock.patch.object(publisher.time, 'monotonic', return_value=1):
            self.f.run_publish(attestation_wait=self.policy, verify_publication=verifier)
        self.assertEqual(self.fake.writes, [])
        verifier.assert_called_once()

    def test_errors_or_invalid_attestation_are_not_retried(self):
        for response, verification in [(publisher.PublishError('read failed'), mock.Mock(return_value=True)),
                                       (({'attestations': [{}]}, None), mock.Mock(side_effect=ValueError('bad signature')))]:
            with self.subTest(response=response):
                self.setUp()
                with mock.patch.object(self.client, '_call', side_effect=response if isinstance(response, Exception) else None,
                                       return_value=None if isinstance(response, Exception) else response) as calls, \
                     mock.patch.object(publisher.time, 'monotonic', return_value=1), \
                     mock.patch.object(publisher.time, 'sleep') as sleep:
                    with self.assertRaises(publisher.PublishError):
                        self.f.run_publish(attestation_wait=self.policy, verify_publication=verification)
                self.assertEqual(calls.call_count, 1)
                sleep.assert_not_called()
                self.assertEqual(self.fake.writes.count('publish'), 1)

    def test_witness_change_during_wait_denies_before_second_poll(self):
        verifier = mock.Mock(return_value=True)
        def drift(_):
            self.f.witness.values['100:v1.2.3']['phase'] = 'prepared'
        with mock.patch.object(self.client, '_call', return_value=({'attestations': []}, None)) as calls, \
             mock.patch.object(publisher.time, 'monotonic', return_value=1), \
             mock.patch.object(publisher.time, 'sleep', side_effect=drift):
            with self.assertRaises(publisher.PublishError):
                self.f.run_publish(attestation_wait=self.policy, verify_publication=verifier)
        self.assertEqual(calls.call_count, 2)
        self.assertEqual(self.fake.writes.count('publish'), 1)
        verifier.assert_not_called()

    def test_deadline_prevents_sleep_and_verification(self):
        verifier = mock.Mock(return_value=True)
        with mock.patch.object(self.client, '_call', return_value=({'attestations': []}, None)), \
             mock.patch.object(publisher.time, 'monotonic', side_effect=[0, 0, 9, 9]), \
             mock.patch.object(publisher.time, 'sleep') as sleep:
            with self.assertRaises(publisher.PublishError):
                self.f.run_publish(attestation_wait=self.policy, verify_publication=verifier)
        sleep.assert_not_called()
        verifier.assert_not_called()

    def test_slow_probe_and_sleeper_cannot_authorize_a_late_verification(self):
        for clock in ([0, 0, 11], [0, 0, 0, 0, 11]):
            with self.subTest(clock=clock):
                self.setUp()
                verifier = mock.Mock(return_value=True)
                with mock.patch.object(self.client, '_call', return_value=({'attestations': []}, None)) as calls, \
                     mock.patch.object(publisher.time, 'monotonic', side_effect=clock), \
                     mock.patch.object(publisher.time, 'sleep'):
                    with self.assertRaises(publisher.PublishError):
                        self.f.run_publish(attestation_wait=self.policy, verify_publication=verifier)
                self.assertEqual(calls.call_count, 2)
                self.assertEqual(self.fake.writes.count('publish'), 1)
                verifier.assert_not_called()

    def test_remote_change_during_poll_denies_before_verification(self):
        verifier = mock.Mock(return_value=True)
        calls = []
        def drift(*_args, **_kwargs):
            calls.append(1)
            if len(calls) == 2:
                self.fake.refs['v1.2.3']['object']['sha'] = 'f' * 40
            return {'attestations': []}, None
        with mock.patch.object(self.client, '_call', side_effect=drift), \
             mock.patch.object(publisher.time, 'monotonic', return_value=1), \
             mock.patch.object(publisher.time, 'sleep') as sleep:
            with self.assertRaises(publisher.PublishError):
                self.f.run_publish(attestation_wait=self.policy, verify_publication=verifier)
        self.assertEqual(len(calls), 2)
        self.assertEqual(self.fake.writes.count('publish'), 1)
        sleep.assert_not_called()
        verifier.assert_not_called()

    def test_authorization_revoked_during_wait_denies_before_next_poll(self):
        verifier = mock.Mock(return_value=True)
        active = [True]
        def revoke(_):
            active[0] = False
        with mock.patch.object(self.client, '_call', return_value=({'attestations': []}, None)) as calls, \
             mock.patch.object(publisher.time, 'monotonic', return_value=1), \
             mock.patch.object(publisher.time, 'sleep', side_effect=revoke):
            with self.assertRaises(publisher.PublishError):
                self.f.run_publish(attestation_wait=self.policy, verify_publication=verifier,
                                   authorize=lambda _name, _pair: active[0])
        self.assertEqual(calls.call_count, 2)
        self.assertEqual(self.fake.writes.count('publish'), 1)
        verifier.assert_not_called()


if __name__ == '__main__':
    unittest.main()
