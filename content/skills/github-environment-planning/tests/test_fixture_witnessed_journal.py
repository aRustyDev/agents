from dataclasses import replace
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release-protection'))
import fixture_witnessed_journal as w


class Journal:
    def __init__(self):
        self.entries = (b'genesis',)
        self.lose_append = False

    def read(self):
        return len(self.entries), self.entries

    def append(self, revision, entry):
        if revision != len(self.entries):
            return False
        self.entries += (entry,)
        if self.lose_append:
            raise OSError('response lost')
        return True


class Witness:
    def __init__(self, state):
        self.state = state
        self.fail = None
        self.calls = 0

    def read(self, pins):
        return self.state

    def compare_and_swap(self, pins, expected, replacement):
        self.calls += 1
        if self.state != expected:
            return False
        if self.fail == ('before', self.calls):
            raise OSError('unavailable')
        self.state = replacement
        if self.fail == ('after', self.calls):
            raise OSError('response lost')
        return True


class TestWitnessedJournal(unittest.TestCase):
    def setUp(self):
        self.pins = w.Pins('api.github.com/repo/1', 'incarnation', 'journal/table-id', 'witness/store-id')
        self.journal = Journal()
        self.witness = Witness(w.WitnessState(self.pins, 'sealed', 1, w.history_digest(self.journal.entries)))
        self.wrapper = self.make()

    def make(self):
        return w.WitnessedJournal(self.journal, self.witness, self.pins)

    def test_append_and_restart_exact_history(self):
        self.assertTrue(self.wrapper.append(1, b'entry'))
        self.assertEqual(self.make().read(), (2, (b'genesis', b'entry')))
        self.assertTrue(self.make().append(2, b'next'))
        with self.assertRaises(w.WitnessError):
            self.make().append(2, b'next')

    def test_missing_pending_fork_and_rollback_denied(self):
        for state in (None, replace(self.witness.state, phase='pending', next_entry_digest='a' * 64),
                      replace(self.witness.state, pins=replace(self.pins, witness_identity='other'))):
            self.witness.state = state
            with self.assertRaises(w.WitnessError):
                self.make().read()
        self.witness.state = w.WitnessState(self.pins, 'sealed', 1, w.history_digest((b'other',)))
        with self.assertRaises(w.WitnessError):
            self.make().read()
        self.witness.state = w.WitnessState(self.pins, 'sealed', 2, w.history_digest((b'genesis', b'entry')))
        with self.assertRaises(w.WitnessError):
            self.make().read()

    def test_conflict_and_ambiguous_reserve_leave_no_append(self):
        self.witness.fail = ('after', 1)
        with self.assertRaises(w.WitnessError):
            self.wrapper.append(1, b'entry')
        self.assertEqual(self.journal.entries, (b'genesis',))
        with self.assertRaises(w.WitnessError):
            self.make().read()
        self.assertEqual(self.witness.calls, 1)

    def test_lost_append_and_seal_hold_pending(self):
        self.journal.lose_append = True
        with self.assertRaises(w.WitnessError):
            self.wrapper.append(1, b'entry')
        with self.assertRaises(w.WitnessError):
            self.make().read()
        self.setUp()
        self.witness.fail = ('before', 2)
        with self.assertRaises(w.WitnessError):
            self.wrapper.append(1, b'entry')
        with self.assertRaises(w.WitnessError):
            self.make().read()

    def test_lost_committed_seal_fails_call_but_is_indistinguishable_on_restart(self):
        self.witness.fail = ('after', 2)
        with self.assertRaises(w.WitnessError):
            self.wrapper.append(1, b'entry')
        self.assertEqual(self.make().read(), (2, (b'genesis', b'entry')))
        self.assertEqual(self.witness.calls, 2)

    def test_compare_and_swap_requires_literal_true(self):
        self.witness.compare_and_swap = lambda *args: 1
        with self.assertRaises(w.WitnessError):
            self.wrapper.append(1, b'entry')
        self.assertEqual(self.journal.entries, (b'genesis',))


    def test_malformed_post_append_read_cannot_seal(self):
        for result in ((2.0, (b'genesis', b'entry')), (2, (b'genesis', bytearray(b'entry')))):
            with self.subTest(result=result):
                self.setUp()
                initial = self.journal.entries
                self.journal.read = lambda: (1, initial) if self.journal.entries == initial else result
                with self.assertRaises(w.WitnessError):
                    self.wrapper.append(1, b'entry')
                self.assertEqual(self.witness.calls, 1)
                self.assertEqual(self.witness.state.phase, 'pending')


if __name__ == '__main__':
    unittest.main()
