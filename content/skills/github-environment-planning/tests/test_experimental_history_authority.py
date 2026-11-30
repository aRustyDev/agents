import hashlib
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release-protection'))
import experimental_checkpoint as checkpoint
import experimental_checkpoint_lock as checkpoint_lock
import experimental_history_authority as history
import experimental_blob_authority as blob
import experimental_request_binding as binding

DOMAIN = 'a' * 64
REPO = 4
TARGET = checkpoint.Target('callback', REPO, 'release', 'approve', 42, 1, 7, 8)


class FakeJournal:
    """A test double, not an independent or rollback-resistant authority."""
    def __init__(self, initial):
        self.entries = [history.enrollment_entry(initial)]
        self.lock = threading.Lock()
        self.raise_after_append = False
        self.append_calls = 0

    def read(self):
        with self.lock:
            return len(self.entries), tuple(self.entries)

    def append(self, expected_revision, entry):
        with self.lock:
            self.append_calls += 1
            if len(self.entries) != expected_revision:
                return False
            self.entries.append(entry)
            if self.raise_after_append:
                raise OSError('simulated lost reply after durable append')
            return True


class Verifier:
    def __init__(self, record, digest, outcome='applied', evidence=b'fixture evidence'):
        self.expected = (record, digest, outcome,
                         hashlib.sha256(b'issue-868/recovery-evidence/v1\0' + evidence).hexdigest(), evidence)
    def verify(self, record, digest, outcome, evidence_digest, evidence):
        if (record, digest, outcome, evidence_digest, evidence) != self.expected:
            raise checkpoint.CheckpointError('evidence mismatch')


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.parts = (b'queue', b'other')
        self.genesis = checkpoint.Record(DOMAIN, 0, 'settled', checkpoint.snapshot_digest(self.parts))
        self.journal = FakeJournal(self.genesis)
        self.authority = history.HistoryAuthority(self.journal, DOMAIN, repository_id=REPO)
        self.control = checkpoint.Checkpoint(self.authority, lambda: self.parts, DOMAIN, repository_id=REPO)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.serialized = checkpoint_lock.SerializedCheckpoint(self.control, str(Path(self.tmp.name).resolve() / 'lock'))

    def settle(self):
        intent = self.authority.read()
        self.serialized.recover_with_history(intent, 'applied', b'fixture evidence',
                                             Verifier(intent, checkpoint.snapshot_digest(self.parts)))
        return intent

    def test_target_is_retained_after_settlement_and_restart(self):
        self.assertEqual(self.control.run(TARGET, lambda: 'executed'), 'executed')
        intent = self.settle()
        restarted = history.HistoryAuthority(self.journal, DOMAIN, repository_id=REPO)
        genesis, persisted, settled = restarted.records()
        self.assertEqual(genesis, self.genesis)
        self.assertEqual(persisted, intent)
        self.assertEqual(persisted.target, TARGET)
        self.assertEqual((settled.phase, settled.generation), ('settled', 2))
        self.assertIsNone(settled.target)
        proof = restarted.recoveries()[2]
        self.assertEqual(proof['outcome'], 'applied')
        self.assertEqual(proof['intent_operation'], intent.operation)
        self.assertNotIn(b'fixture evidence', b''.join(self.journal.entries))

    def test_preflight_target_is_retained_after_settlement(self):
        target = checkpoint.Target('preflight', REPO, 'preflight', 'submit')
        self.control.run(target, lambda: None)
        self.settle()
        self.assertEqual(self.authority.records()[1].target, target)

    def test_generic_settlement_is_unavailable(self):
        self.control.run(TARGET, lambda: None)
        intent = self.authority.read()
        class LegacyVerifier:
            def verify(self, *_):
                return None
        with self.assertRaises(history.HistoryError):
            self.serialized.recover(intent, b'ignored', LegacyVerifier())
        self.assertEqual(self.journal.append_calls, 1)
        self.assertEqual(self.authority.read(), intent)

    def test_wrong_outcome_evidence_or_intent_cannot_settle(self):
        self.control.run(TARGET, lambda: None)
        intent = self.authority.read()
        verifier = Verifier(intent, checkpoint.snapshot_digest(self.parts))
        for outcome, evidence in (('not_applied', b'fixture evidence'), ('applied', b'other'),
                                  ('unknown', b'fixture evidence'), ('applied', b''),
                                  ('applied', b'x' * 65537)):
            with self.subTest(outcome=outcome, length=len(evidence)):
                with self.assertRaises(checkpoint.CheckpointError):
                    self.serialized.recover_with_history(intent, outcome, evidence, verifier)
        other = checkpoint.Record(DOMAIN, intent.generation, 'intent', intent.digest, 'b' * 32, TARGET)
        with self.assertRaises(checkpoint_lock.LockError):
            self.serialized.recover_with_history(other, 'applied', b'fixture evidence', verifier)
        self.assertEqual(self.journal.append_calls, 1)
        self.assertEqual(self.authority.read(), intent)

    def test_history_v1_and_mismatched_recovery_fields_are_rejected(self):
        legacy = json.loads(self.journal.entries[0])
        legacy['version'] = 1
        del legacy['recovery']
        original_genesis = self.journal.entries[0]
        self.journal.entries[0] = json.dumps(legacy, sort_keys=True, separators=(',', ':')).encode('ascii')
        with self.assertRaises(history.HistoryError):
            self.authority.read()
        self.journal.entries[0] = original_genesis
        self.control.run(TARGET, lambda: None)
        self.settle()
        entry = json.loads(self.journal.entries[-1])
        for key, wrong in (('outcome', 'unknown'), ('evidence_digest', 'not-a-digest'),
                           ('intent_operation', 'f' * 32), ('repository_id', REPO + 1),
                           ('intent_digest', 'f' * 64)):
            modified = json.loads(json.dumps(entry))
            modified['recovery'][key] = wrong
            self.journal.entries[-1] = json.dumps(modified, sort_keys=True, separators=(',', ':')).encode('ascii')
            with self.subTest(field=key), self.assertRaises(history.HistoryError):
                self.authority.read()
        self.journal.entries[-1] = json.dumps(entry, sort_keys=True, separators=(',', ':')).encode('ascii')

    def test_other_authority_cannot_be_used_for_history_recovery(self):
        class OtherAuthority:
            def read(self):
                return self.genesis
        control = checkpoint.Checkpoint(OtherAuthority(), lambda: self.parts, DOMAIN, repository_id=REPO)
        serialized = checkpoint_lock.SerializedCheckpoint(control, str(Path(self.tmp.name).resolve() / 'other'))
        with self.assertRaises(checkpoint_lock.LockError):
            serialized.recover_with_history(self.genesis, 'applied', b'fixture evidence', None)

    def test_concurrent_authority_settlement_fails_conditional_append(self):
        self.control.run(TARGET, lambda: None)
        intent = self.authority.read()
        journal = self.journal
        class ConcurrentVerifier:
            def verify(self, record, digest, outcome, evidence_digest, evidence):
                # Model an independent authority actor committing first. The
                # journal's atomic conditional append must reject this caller.
                recovery = {'outcome': outcome, 'evidence_digest': evidence_digest,
                            'intent_operation': record.operation, 'repository_id': REPO,
                            'intent_digest': hashlib.sha256(blob._encode(record)).hexdigest()}
                previous = hashlib.sha256(journal.entries[-1]).hexdigest()
                settled = checkpoint.Record(DOMAIN, record.generation + 1, 'settled', digest)
                self_result = journal.append(len(journal.entries), history._entry(2, previous, settled, recovery))
                if not self_result:
                    raise AssertionError('failed to simulate concurrent authority update')
        with self.assertRaises(history.HistoryError):
            self.serialized.recover_with_history(intent, 'applied', b'fixture evidence', ConcurrentVerifier())
        self.assertEqual(self.authority.read().phase, 'settled')
        self.assertEqual(self.journal.append_calls, 3)

    def test_history_recovery_cannot_enter_verifier_while_serialized_action_active(self):
        started, release = threading.Event(), threading.Event()
        errors, verifications = [], []
        def action():
            started.set()
            if not release.wait(5):
                raise RuntimeError('test action timed out')
        def run():
            try:
                self.serialized.run(TARGET, action)
            except Exception as exc:
                errors.append(exc)
        class SpyVerifier:
            def verify(self, *_):
                verifications.append('called')
        worker = threading.Thread(target=run)
        worker.start()
        try:
            self.assertTrue(started.wait(5))
            intent = self.authority.read()
            with self.assertRaises(checkpoint_lock.LockError):
                self.serialized.recover_with_history(intent, 'applied', b'fixture evidence', SpyVerifier())
            self.assertEqual(verifications, [])
            self.assertEqual(self.journal.append_calls, 1)
        finally:
            release.set()
            worker.join(5)
        self.assertFalse(worker.is_alive())
        self.assertEqual(errors, [])

    def test_mock_dispatch_history_and_local_rollback_block_next_action(self):
        # Integrated local model only: the fake journal, client and verifier do
        # not qualify a real authority, request fence or GitHub callback.
        parts = [*self.parts]
        requests = []
        class Client:
            def get(client, path):
                requests.append(('GET', path))
                return {'id': REPO, 'full_name': 'owner/repo'}
            def post(client, path, body):
                requests.append(('POST', path, body))
                parts[0] = b'queue-after-callback'
        raw = checkpoint.Checkpoint(self.authority, lambda: tuple(parts), DOMAIN, repository_id=REPO)
        with tempfile.TemporaryDirectory() as directory:
            serialized = checkpoint_lock.SerializedCheckpoint(raw, str(Path(directory).resolve() / 'lock'))
            dispatcher = binding.BoundDispatcher(
                serialized, binding.Repository(REPO, 'owner', 'repo', 'release', 'ENABLE_RELEASE'), Client())
            dispatcher.execute(TARGET)
            intent = self.authority.read()
            digest = checkpoint.snapshot_digest(tuple(parts))
            serialized.recover_with_history(intent, 'applied', b'fixture evidence', Verifier(intent, digest))
            self.assertEqual(self.authority.records()[1].target, TARGET)
            self.assertEqual(requests, [
                ('GET', '/repos/owner/repo'),
                ('POST', '/repos/owner/repo/actions/runs/42/deployment_protection_rule',
                 {'environment_name': 'release', 'state': 'approved'})])
            parts[:] = self.parts
            calls_before = list(requests)
            next_target = checkpoint.Target('callback', REPO, 'release', 'approve', 43, 1, 9, 10)
            with self.assertRaises(binding.BindingError):
                dispatcher.execute(next_target)
            self.assertEqual(requests, calls_before)

    def test_lost_append_reply_leaves_intent_and_action_unexecuted(self):
        self.journal.raise_after_append = True
        effects = []
        with self.assertRaises(OSError):
            self.control.run(TARGET, lambda: effects.append('callback'))
        self.assertEqual(effects, [])
        self.assertEqual(self.journal.append_calls, 1)
        self.assertEqual(self.authority.read().target, TARGET)
        self.journal.raise_after_append = False
        with self.assertRaises(checkpoint.CheckpointError):
            self.control.run(TARGET, lambda: effects.append('retry'))
        self.assertEqual(effects, [])

    def test_failed_conditional_append_does_not_execute(self):
        self.journal.append = lambda *_: False
        effects = []
        with self.assertRaises(checkpoint.CheckpointError):
            self.control.run(TARGET, lambda: effects.append('callback'))
        self.assertEqual(effects, [])

    def test_ambiguous_append_or_unavailable_read_never_executes(self):
        effects = []
        self.journal.append = lambda *_: None
        with self.assertRaises(history.HistoryError):
            self.control.run(TARGET, lambda: effects.append('callback'))
        self.journal.read = lambda: (_ for _ in ()).throw(OSError('unavailable'))
        with self.assertRaises(OSError):
            self.control.run(TARGET, lambda: effects.append('callback'))
        self.assertEqual(effects, [])

    def test_revision_must_match_full_history_length(self):
        entries = tuple(self.journal.entries)
        for revision in (0, 2, True):
            self.journal.read = lambda: (revision, entries)
            with self.assertRaises(history.HistoryError):
                self.authority.read()

    def test_lost_settlement_reply_never_replays_append(self):
        self.control.run(TARGET, lambda: None)
        intent = self.authority.read()
        self.journal.raise_after_append = True
        with self.assertRaises(OSError):
            self.serialized.recover_with_history(intent, 'applied', b'fixture evidence',
                                                 Verifier(intent, checkpoint.snapshot_digest(self.parts)))
        self.assertEqual(self.journal.append_calls, 2)
        self.assertEqual(self.authority.read().phase, 'settled')
        with self.assertRaises((checkpoint.CheckpointError, checkpoint_lock.LockError)):
            self.serialized.recover_with_history(intent, 'applied', b'fixture evidence',
                                                 Verifier(intent, checkpoint.snapshot_digest(self.parts)))
        self.assertEqual(self.journal.append_calls, 2)

    def test_incomplete_modified_or_reordered_history_is_rejected(self):
        self.control.run(TARGET, lambda: None)
        self.settle()
        original = list(self.journal.entries)
        changed = json.loads(original[0])
        changed['record'] = changed['record'].replace(self.genesis.digest, 'b' * 64)
        corrupted = json.dumps(changed, sort_keys=True, separators=(',', ':')).encode('ascii')
        for entries in ([corrupted, *original[1:]], [original[0], original[2]],
                        [original[1], original[0], original[2]], [], [b'not json']):
            with self.subTest(entries=entries):
                self.journal.entries = list(entries)
                with self.assertRaises(checkpoint.CheckpointError):
                    self.authority.read()
        self.journal.entries = original

    def test_foreign_domain_repository_and_bad_genesis_fail(self):
        bad_genesis = checkpoint.Record('b' * 64, 0, 'settled', self.genesis.digest)
        foreign = history.HistoryAuthority(FakeJournal(bad_genesis), DOMAIN, repository_id=REPO)
        with self.assertRaises(checkpoint.CheckpointError):
            foreign.read()
        foreign_target = checkpoint.Target('callback', 5, 'release', 'approve', 42, 1, 7, 8)
        replacement = checkpoint.Record(DOMAIN, 1, 'intent', self.genesis.digest, 'a' * 32, foreign_target)
        with self.assertRaises(checkpoint.CheckpointError):
            self.authority.compare_and_swap(self.genesis, replacement)
        self.assertEqual(self.journal.append_calls, 0)
        with self.assertRaises(checkpoint.CheckpointError):
            history.enrollment_entry(replacement)

    def test_capacity_reserves_room_for_settlement(self):
        authority = history.HistoryAuthority(self.journal, DOMAIN, repository_id=REPO, max_entries=3)
        control = checkpoint.Checkpoint(authority, lambda: self.parts, DOMAIN, repository_id=REPO)
        serialized = checkpoint_lock.SerializedCheckpoint(control, str(Path(self.tmp.name).resolve() / 'lock'))
        control.run(TARGET, lambda: None)
        intent = authority.read()
        serialized.recover_with_history(intent, 'applied', b'fixture evidence',
                                        Verifier(intent, checkpoint.snapshot_digest(self.parts)))
        with self.assertRaises(checkpoint.CheckpointError):
            control.run(TARGET, lambda: self.fail('no capacity'))
        self.assertEqual(len(self.journal.entries), 3)

    def test_competing_reservations_allow_only_one_append(self):
        barrier = threading.Barrier(2)
        original_read = self.journal.read
        def read():
            value = original_read()
            barrier.wait(timeout=5)
            return value
        self.journal.read = read
        results = []
        def contender(op):
            intent = checkpoint.Record(DOMAIN, 1, 'intent', self.genesis.digest, op * 32, TARGET)
            results.append(self.authority.compare_and_swap(self.genesis, intent))
        workers = [threading.Thread(target=contender, args=(op,)) for op in ('a', 'b')]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join(5)
            self.assertFalse(worker.is_alive())
        self.assertCountEqual(results, [True, False])
        self.assertEqual(len(self.journal.entries), 2)

    def test_rollback_of_authority_itself_is_not_detectable(self):
        # Counterexample: a coherent older signed/hash-linked prefix has no
        # evidence of entries an untrusted journal hides. Freshness and
        # no-rollback guarantees must be enforced independently of this client.
        self.control.run(TARGET, lambda: None)
        self.settle()
        self.journal.entries = self.journal.entries[:1]
        self.assertEqual(self.authority.read(), self.genesis)

    def test_valid_tail_replacement_is_not_detectable_without_journal_integrity(self):
        # A hash chain alone does not authenticate the last record: an
        # authority which can replace entries can rewrite a valid tail.
        self.control.run(TARGET, lambda: None)
        changed = checkpoint.Target('callback', REPO, 'release', 'reject', 42, 1, 7, 8)
        old = self.authority.read()
        rewritten = checkpoint.Record(DOMAIN, 1, 'intent', old.digest, old.operation, changed)
        import hashlib
        previous = hashlib.sha256(self.journal.entries[0]).hexdigest()
        self.journal.entries[1] = history._entry(1, previous, rewritten)
        self.assertEqual(self.authority.read().target, changed)


if __name__ == '__main__':
    unittest.main()
