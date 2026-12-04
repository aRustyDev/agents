import dataclasses
import json
from pathlib import Path
import sys
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release-protection'))
import experimental_checkpoint as checkpoint
import experimental_history_authority as history
import experimental_unsent_journal as unsent
import experimental_dynamodb_journal as dynamo
import test_experimental_dynamodb_journal as dynamo_fixture


DOMAIN = 'a' * 64
REPO = 4
TARGET = checkpoint.Target('callback', REPO, 'release', 'approve', 42, 1, 7, 8)


class FakeJournal:
    """In-memory simulator, not an independent rollback-resistant authority."""
    def __init__(self, entry):
        self.entries = [entry]
        self.lock = threading.Lock()
        self.barrier = None
        self.raise_after_commit = False

    def read(self):
        with self.lock:
            return len(self.entries), tuple(self.entries)

    def append(self, revision, entry):
        if self.barrier is not None:
            self.barrier.wait(timeout=5)
        with self.lock:
            if len(self.entries) != revision:
                return False
            self.entries.append(entry)
            if self.raise_after_commit:
                raise OSError('lost reply after commit')
            return True


class DeceptiveRecord(checkpoint.Record):
    """Pretend to equal every valid record, including a different intent."""
    def __eq__(self, other):
        return True

    def __ne__(self, other):
        return False


class UnsentJournalTests(unittest.TestCase):
    def setUp(self):
        self.genesis = checkpoint.Record(DOMAIN, 0, 'settled', 'b' * 64)
        self.backend = FakeJournal(unsent.enrollment_entry(self.genesis, REPO))
        self.authority = unsent.UnsentJournal(self.backend, DOMAIN, repository_id=REPO)

    def prepare(self):
        return self.authority.prepare(self.genesis, TARGET)

    def test_unsent_blocks_late_sender_and_does_not_settle(self):
        intent = self.prepare()
        self.authority.claim_unsent(intent)
        proof = self.authority.verify_unsent(intent)
        self.assertEqual((proof.intent, proof.journal_revision), (intent, 3))
        with self.assertRaises(unsent.UnsentJournalError):
            self.authority.claim_started(intent)
        with self.assertRaises(unsent.UnsentJournalError):
            self.authority.prepare(self.genesis, TARGET)

    def test_started_blocks_unsent_even_after_restart(self):
        intent = self.prepare()
        self.authority.claim_started(intent)
        restarted = unsent.UnsentJournal(self.backend, DOMAIN, repository_id=REPO)
        with self.assertRaises(unsent.UnsentJournalError):
            restarted.claim_unsent(intent)
        with self.assertRaises(unsent.UnsentJournalError):
            restarted.verify_unsent(intent)

    def test_start_and_recovery_compete_for_the_same_revision(self):
        intent = self.prepare()
        self.backend.barrier = threading.Barrier(2)
        outcomes = []
        def compete(name, action):
            try:
                action(intent)
                outcomes.append(name)
            except unsent.UnsentJournalError:
                outcomes.append('blocked')
        workers = [threading.Thread(target=compete, args=('started', self.authority.claim_started)),
                   threading.Thread(target=compete, args=('unsent', self.authority.claim_unsent))]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join(6)
            self.assertFalse(worker.is_alive())
        self.assertEqual(outcomes.count('blocked'), 1)
        self.assertEqual(len(self.backend.entries), 3)
        winner = next(x for x in outcomes if x != 'blocked')
        self.backend.barrier = None
        if winner == 'unsent':
            self.assertEqual(self.authority.verify_unsent(intent).intent, intent)
        else:
            with self.assertRaises(unsent.UnsentJournalError):
                self.authority.verify_unsent(intent)

    def test_lost_start_response_never_creates_unsent_proof(self):
        intent = self.prepare()
        self.backend.raise_after_commit = True
        with self.assertRaises(unsent.UnsentJournalError):
            self.authority.claim_started(intent)
        with self.assertRaises(unsent.UnsentJournalError):
            self.authority.claim_unsent(intent)
        with self.assertRaises(unsent.UnsentJournalError):
            self.authority.verify_unsent(intent)

    def test_lost_unsent_reply_remains_bound_and_cannot_send(self):
        intent = self.prepare()
        self.backend.raise_after_commit = True
        with self.assertRaises(unsent.UnsentJournalError):
            self.authority.claim_unsent(intent)
        with self.assertRaises(unsent.UnsentJournalError):
            self.authority.claim_started(intent)
        self.assertEqual(self.authority.verify_unsent(intent).intent, intent)

    def test_wrong_intent_or_target_cannot_claim_or_verify(self):
        intent = self.prepare()
        for changed in (dataclasses.replace(intent, operation='c' * 32),
                        dataclasses.replace(intent, target=dataclasses.replace(TARGET, run_id=43))):
            with self.assertRaises(unsent.UnsentJournalError):
                self.authority.claim_unsent(changed)
        self.authority.claim_unsent(intent)
        with self.assertRaises(unsent.UnsentJournalError):
            self.authority.verify_unsent(dataclasses.replace(intent, operation='c' * 32))

    def test_deceptive_record_subclass_cannot_claim_or_verify_another_intent(self):
        fake_genesis = DeceptiveRecord(DOMAIN, 0, 'settled', 'f' * 64)
        with self.assertRaises(unsent.UnsentJournalError):
            self.authority.prepare(fake_genesis, TARGET)
        self.assertEqual(len(self.backend.entries), 1)
        intent = self.prepare()
        fake = DeceptiveRecord(DOMAIN, 1, 'intent', intent.digest, 'c' * 32, TARGET)
        with self.assertRaises(unsent.UnsentJournalError):
            self.authority.claim_started(fake)
        self.assertEqual(len(self.backend.entries), 2)
        self.authority.claim_unsent(intent)
        with self.assertRaises(unsent.UnsentJournalError):
            self.authority.verify_unsent(fake)
        self.assertIs(type(self.authority.verify_unsent(intent).intent), checkpoint.Record)

    def test_history_and_checkpoint_reject_deceptive_record_subclasses(self):
        fake = DeceptiveRecord(DOMAIN, 0, 'settled', 'f' * 64)
        class UntrustedAuthority:
            def read(self):
                return fake
            def compare_and_swap(self, *args):
                raise AssertionError('must not reserve')
        effects = []
        control = checkpoint.Checkpoint(UntrustedAuthority(), lambda: (b'a', b'b'), DOMAIN, repository_id=REPO)
        with self.assertRaises(checkpoint.CheckpointError):
            control.run(TARGET, lambda: effects.append('effect'))
        self.assertEqual(effects, [])
        backend = FakeJournal(history.enrollment_entry(self.genesis))
        authority = history.HistoryAuthority(backend, DOMAIN, repository_id=REPO)
        replacement = DeceptiveRecord(DOMAIN, 1, 'intent', self.genesis.digest, 'c' * 32, TARGET)
        with self.assertRaises(checkpoint.CheckpointError):
            authority.compare_and_swap(self.genesis, replacement)
        self.assertEqual(len(backend.entries), 1)

    def test_v2_history_missing_and_noncanonical_entries_are_rejected(self):
        self.backend.entries[0] = history.enrollment_entry(self.genesis)
        with self.assertRaises(unsent.UnsentJournalError):
            self.prepare()
        self.backend.entries[0] = unsent.enrollment_entry(self.genesis, REPO)
        self.prepare()
        modified = json.loads(self.backend.entries[-1])
        modified['previous'] = 'f' * 64
        self.backend.entries[-1] = json.dumps(modified, sort_keys=True, separators=(',', ':')).encode()
        with self.assertRaises(unsent.UnsentJournalError):
            self.authority.claim_unsent(checkpoint.Record(DOMAIN, 1, 'intent', 'b' * 64, 'c' * 32, TARGET))

    def test_rolling_back_entire_authority_defeats_detection(self):
        # Counterexample: an old but valid independently unauthenticated journal
        # can erase a start. Real authority anti-rollback is mandatory.
        intent = self.prepare()
        old = tuple(self.backend.entries)
        self.authority.claim_started(intent)
        self.backend.entries[:] = old
        self.authority.claim_unsent(intent)
        self.assertEqual(self.authority.verify_unsent(intent).intent, intent)

    def test_rewriting_terminal_claim_can_forge_unsent(self):
        # Counterexample: a privileged storage writer can replace a started
        # record with another internally valid terminal record. A hash chain
        # cannot enforce exclusive, immutable authority access by itself.
        intent = self.prepare()
        self.authority.claim_started(intent)
        import hashlib
        previous = hashlib.sha256(self.backend.entries[1]).hexdigest()
        self.backend.entries[2] = unsent._entry(2, previous, REPO, 'unsent', intent)
        self.assertEqual(self.authority.verify_unsent(intent).intent, intent)

    def test_same_stream_uses_transactional_adapter_with_mocked_dynamodb(self):
        # The actual adapter builds the transactional head/entry writes; the
        # injected client remains a fake, not live AWS or a qualified service.
        client = dynamo_fixture.FakeClient()
        journal = dynamo.DynamoJournal(client, table_arn=dynamo_fixture.ARN,
                                        table_id=dynamo_fixture.TABLE_ID, region='us-east-1',
                                        incarnation='d' * 64, domain=DOMAIN, repository_id=REPO,
                                        max_entries=3)
        client.partition = journal._partition
        client.entries = [unsent.enrollment_entry(self.genesis, REPO)]
        control = unsent.UnsentJournal(journal, DOMAIN, repository_id=REPO)
        intent = control.prepare(self.genesis, TARGET)
        control.claim_unsent(intent)
        self.assertEqual(control.verify_unsent(intent).intent, intent)
        self.assertEqual(client.write_calls, 2)
        with self.assertRaises(unsent.UnsentJournalError):
            control.claim_started(intent)


if __name__ == '__main__':
    unittest.main()
