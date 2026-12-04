"""Race and replacement counterexamples for the in-memory fixture floor."""
import concurrent.futures
import hashlib
import json
import threading
import unittest
from dataclasses import replace

import test_experimental_fixture_witness_continuity as fixture
import experimental_blob_authority as blob
import experimental_fixture_witness as witness
import experimental_fixture_witness_floor as floor
import experimental_history_authority as history


class WitnessFloorModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.WitnessContinuityTests.setUpClass()

    @classmethod
    def tearDownClass(cls):
        fixture.WitnessContinuityTests.tearDownClass()

    def setUp(self):
        self.f = fixture.WitnessContinuityTests('test_valid_extension_and_same_head')
        self.f.setUp()
        self.authority = floor.FixtureWitnessFloor(self.f.pins, self.f.floor)

    def fork(self):
        last = json.loads(self.f.entries[-1])
        record = blob._decode(last['record'].encode('ascii'))
        changed = replace(record, target=replace(record.target, attempt=2))
        entry = history._entry(7, hashlib.sha256(self.f.entries[6]).hexdigest(), changed, last['recovery'])
        return self.f.row(8, entry), (self.f.entries[6], entry)

    def test_two_valid_competing_forks_cannot_both_advance_same_floor(self):
        other, other_entries = self.fork()
        barrier = threading.Barrier(2)

        def submit(row, entries):
            barrier.wait(timeout=5)
            return self.authority.compare_and_advance(self.f.floor, row, entries)

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            a = pool.submit(submit, self.f.current, self.f.entries[6:])
            b = pool.submit(submit, other, other_entries)
            results = [a.result(timeout=5), b.result(timeout=5)]
        self.assertEqual(sorted(results), [False, True])
        self.assertEqual(self.authority.read(), self.f.current if results[0] else other)

    def test_stale_read_cannot_overwrite_an_intervening_advance(self):
        observed = self.authority.read()
        self.assertTrue(self.authority.compare_and_advance(observed, self.f.current, self.f.entries[6:]))
        other, other_entries = self.fork()
        self.assertFalse(self.authority.compare_and_advance(observed, other, other_entries))
        self.assertEqual(self.authority.read(), self.f.current)

    def test_equal_revision_fork_rejected_when_floor_matches(self):
        old = self.authority.read()
        fork = {**old, 'head': {'S': '0' * 64}}
        with self.assertRaises(witness.FixtureWitnessError):
            self.authority.compare_and_advance(old, fork, ())
        self.assertEqual(self.authority.read(), old)

    def test_caller_chosen_head_requires_the_exact_linked_suffix(self):
        old = self.authority.read()
        forged = {**self.f.current, 'head': {'S': '0' * 64}}
        for row, entries in ((forged, self.f.entries[6:]), (self.f.current, ())):
            with self.subTest(row=row), self.assertRaises(witness.FixtureWitnessError):
                self.authority.compare_and_advance(old, row, entries)
        self.assertEqual(self.authority.read(), old)

    def test_same_revision_noop_does_not_count_as_an_advance(self):
        old = self.authority.read()
        with self.assertRaises(witness.FixtureWitnessError):
            self.authority.compare_and_advance(old, old, ())
        self.assertEqual(self.authority.read(), old)

    def test_well_formed_caller_fork_is_not_proof_of_authorized_history(self):
        # Hash-link validity alone cannot authenticate the writer or the
        # transition. A fabricated but linked fork is accepted by this model.
        other, other_entries = self.fork()
        self.assertTrue(self.authority.compare_and_advance(self.f.floor, other, other_entries))
        self.assertEqual(self.authority.read(), other)

    def test_read_cannot_modify_floor_by_alias(self):
        observed = self.authority.read()
        observed['head']['S'] = '0' * 64
        self.assertEqual(self.authority.read(), self.f.floor)

    def test_replacing_the_authority_with_old_state_defeats_model(self):
        self.assertTrue(self.authority.compare_and_advance(self.f.floor, self.f.current, self.f.entries[6:]))
        # A privileged actor that can replace the authority can restore its
        # old floor; this model provides no durable or administrative boundary.
        restored = floor.FixtureWitnessFloor(self.f.pins, self.f.floor)
        other, other_entries = self.fork()
        self.assertTrue(restored.compare_and_advance(self.f.floor, other, other_entries))
        self.assertNotEqual(restored.read(), self.authority.read())


if __name__ == '__main__':
    unittest.main()
