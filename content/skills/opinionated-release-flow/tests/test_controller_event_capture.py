"""Local capture tests; no GitHub token, network or event-origin authority."""
import copy
import hashlib
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release'))
import controller_event_capture as capture
import controller_event_witness as witness
import job_witness
import test_controller_event_witness as fixture


class ControllerEventCaptureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.ControllerEventWitnessTests.setUpClass()

    @classmethod
    def tearDownClass(cls):
        fixture.ControllerEventWitnessTests.tearDownClass()

    def setUp(self):
        self.f = fixture.ControllerEventWitnessTests('test_signed_capture_and_link_require_separate_authorities')
        self.f.setUp()
        # macOS often exposes /tmp as a symlink, while Linux uses /tmp itself.
        # The capture intentionally rejects symlinked path components.
        temp_root = os.path.realpath(tempfile.gettempdir())
        self.directory = tempfile.TemporaryDirectory(prefix='event-capture-test-', dir=temp_root)
        self.addCleanup(self.directory.cleanup)
        self.path = os.path.join(self.directory.name, 'event.json')
        Path(self.path).write_bytes(self.f.raw)
        job = self.f.policy.expected_job
        self.env = {'GITHUB_EVENT_NAME': 'workflow_run', 'GITHUB_EVENT_PATH': self.path,
                    'GITHUB_REPOSITORY': job.repository, 'GITHUB_REPOSITORY_ID': str(job.repository_id),
                    'GITHUB_REF': job.ref, 'GITHUB_SHA': job.sha, 'GITHUB_WORKFLOW_REF': job.workflow_ref,
                    'GITHUB_WORKFLOW_SHA': job.workflow_sha, 'GITHUB_RUN_ID': str(job.run_id),
                    'GITHUB_RUN_ATTEMPT': str(job.run_attempt)}

    def read(self, *, path=None, env=None):
        return capture.capture(self.f.policy, event_path=path or self.path, environment=env or self.env)

    def test_exact_event_bytes_feed_existing_witness_validation(self):
        result = self.read()
        self.assertEqual(result.raw, self.f.raw)
        self.assertEqual(result.digest, 'sha256:' + hashlib.sha256(self.f.raw).hexdigest())
        self.assertTrue(witness._event(result.raw, self.f.policy))
        self.assertNotIn(self.f.raw.decode(), repr(result))
        self.assertEqual(Path(self.path).read_bytes(), self.f.raw)

    def test_captured_bytes_are_accepted_by_actual_signed_witness(self):
        result = self.read()
        self.assertEqual(result.digest, self.f.event_sha)
        service = self.f.service()
        challenge = service.challenge()
        token = self.f.token(challenge)
        envelope = service.sign(challenge['nonce'], token, result.raw)
        self.assertTrue(self.f.verify_envelope(envelope))
        self.assertNotIn(token, repr(envelope))
        self.assertNotIn(result.raw.decode(), repr(envelope))

    def test_runner_identity_and_path_are_pinned(self):
        for key in self.env:
            changed = dict(self.env, **{key: self.env[key] + '-wrong'})
            with self.subTest(key=key), self.assertRaises(capture.CaptureDenied):
                self.read(env=changed)
        for bad in ('relative/event.json', self.path + '/..', self.path + '\n'):
            with self.subTest(path=bad), self.assertRaises(capture.CaptureDenied):
                self.read(path=bad, env=dict(self.env, GITHUB_EVENT_PATH=bad))

    def test_invalid_event_and_duplicate_fields_deny(self):
        event = copy.deepcopy(self.f.event)
        event['workflow_run']['run_attempt'] += 1
        Path(self.path).write_bytes(job_witness._canonical(event))
        with self.assertRaises(capture.CaptureDenied): self.read()
        Path(self.path).write_bytes(b'{"action":"completed","action":"completed"}')
        with self.assertRaises(capture.CaptureDenied): self.read()
        Path(self.path).write_bytes(b'')
        with self.assertRaises(capture.CaptureDenied): self.read()
        Path(self.path).write_bytes(b'x' * (witness.MAX_EVENT + 1))
        with self.assertRaises(capture.CaptureDenied): self.read()

    def test_symlinks_and_nonregular_files_deny(self):
        target = self.path + '.target'
        os.rename(self.path, target)
        os.symlink(target, self.path)
        with self.assertRaises(capture.CaptureDenied): self.read()
        os.unlink(self.path)
        os.mkdir(self.path)
        with self.assertRaises(capture.CaptureDenied): self.read()
        nested = os.path.join(self.directory.name, 'linked')
        os.symlink(self.directory.name, nested)
        child = os.path.join(nested, 'event.json.target')
        with self.assertRaises(capture.CaptureDenied):
            self.read(path=child, env=dict(self.env, GITHUB_EVENT_PATH=child))

    def test_replacement_while_reading_denies(self):
        original_read = os.read
        replaced = []
        def replace_after_read(fd, count):
            chunk = original_read(fd, count)
            if chunk and not replaced:
                other = self.path + '.replacement'
                Path(other).write_bytes(self.f.raw)
                os.replace(other, self.path)
                replaced.append(True)
            return chunk
        with mock.patch.object(capture.os, 'read', side_effect=replace_after_read):
            with self.assertRaises(capture.CaptureDenied): self.read()
        self.assertEqual(replaced, [True])

    def test_in_place_change_while_reading_denies(self):
        original_read = os.read
        mutated = []
        def append_after_read(fd, count):
            chunk = original_read(fd, count)
            if chunk and not mutated:
                with open(self.path, 'ab') as out:
                    out.write(b' ')
                mutated.append(True)
            return chunk
        with mock.patch.object(capture.os, 'read', side_effect=append_after_read):
            with self.assertRaises(capture.CaptureDenied): self.read()
        self.assertEqual(mutated, [True])

    def test_caller_policy_change_during_read_denies(self):
        candidate = self.f.policy.candidate
        original_head = candidate.final_head_sha
        altered_head = '9' * 40
        self.assertNotEqual(original_head, altered_head)
        self.addCleanup(object.__setattr__, candidate, 'final_head_sha', original_head)
        event = copy.deepcopy(self.f.event)
        event['workflow_run']['head_sha'] = altered_head
        Path(self.path).write_bytes(job_witness._canonical(event))
        original_read = os.read
        mutated = []
        def mutate_after_read(fd, count):
            chunk = original_read(fd, count)
            if chunk and not mutated:
                object.__setattr__(candidate, 'final_head_sha', altered_head)
                mutated.append(True)
            return chunk
        with mock.patch.object(capture.os, 'read', side_effect=mutate_after_read):
            with self.assertRaises(capture.CaptureDenied): self.read()
        self.assertEqual(mutated, [True])


if __name__ == '__main__': unittest.main()
