"""Untrusted fixture data versus a separately protected history floor."""
import hashlib
import json
import unittest
from dataclasses import replace

import test_experimental_recovery_witness as fixture

import experimental_blob_authority as blob
import experimental_fixture_witness as witness
import experimental_fixture_witness_continuity as continuity
import experimental_history_authority as history
import recovery_attestation as attestation


class WitnessContinuityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.signed_fixture.RecoveryAssertionTests.setUpClass()

    @classmethod
    def tearDownClass(cls):
        fixture.signed_fixture.RecoveryAssertionTests.doClassCleanups()

    def setUp(self):
        self.data = fixture.IndependentWitnessTests('test_journal_only_rollback_rejected_against_preserved_witness')
        self.data.setUp()
        self.pins = fixture.FixtureWitnessDecoderTests('test_exact_synthetic_row')
        self.pins.setUp()
        # The history in this fixture and the witness pins share this domain.
        self.pins = replace(self.pins.pins, domain=self.data.signed.domain,
                            incarnation=self.data.sample.incarnation)
        self.entries = tuple(self.data.journal)
        self.floor = self.row(6, self.entries[5])
        self.current = self.row(8, self.entries[7])

    def row(self, revision, entry):
        p = self.pins
        return {'pk': {'S': 'witness'}, 'version': {'N': '1'},
                'domain': {'S': p.domain}, 'incarnation': {'S': p.incarnation},
                'journal_arn': {'S': p.journal_arn}, 'journal_id': {'S': p.journal_id},
                'witness_arn': {'S': p.witness_arn}, 'witness_id': {'S': p.witness_id},
                'revision': {'N': str(revision)}, 'head': {'S': hashlib.sha256(entry).hexdigest()}}

    def test_valid_extension_and_same_head(self):
        self.assertEqual(continuity.check_extension(self.floor, self.current, self.pins, self.entries[6:]),
                         (8, self.current['head']['S']))
        self.assertEqual(continuity.check_extension(self.floor, self.floor, self.pins, ()),
                         (6, self.floor['head']['S']))

    def test_rollback_and_equal_revision_fork_are_denied(self):
        for row in (self.row(5, self.entries[4]),
                    {**self.floor, 'head': {'S': '0' * 64}}):
            with self.subTest(row=row), self.assertRaises(witness.FixtureWitnessError):
                continuity.check_extension(self.floor, row, self.pins, ())

    def test_changed_links_records_and_length_are_denied(self):
        fork = json.loads(self.entries[6])
        fork['previous'] = '0' * 64
        changed_link = attestation._canonical(fork)
        for appended in ((), self.entries[6:7], self.entries[5:],
                         (changed_link, self.entries[7]),
                         (self.entries[6] + b' ', self.entries[7])):
            with self.subTest(appended=appended), self.assertRaises(witness.FixtureWitnessError):
                continuity.check_extension(self.floor, self.current, self.pins, appended)

    def test_cross_domain_rehashed_extension_is_denied(self):
        # Rebuild the entire suffix and current head so that the hashes match;
        # a canonical but foreign-domain entry still cannot extend these pins.
        item = json.loads(self.entries[6])
        record = blob._decode(item['record'].encode('ascii'))
        foreign = history._entry(6, self.floor['head']['S'], replace(record, domain='0' * 64), item['recovery'])
        last = json.loads(self.entries[7])
        last_record = blob._decode(last['record'].encode('ascii'))
        next_entry = history._entry(7, hashlib.sha256(foreign).hexdigest(), last_record, last['recovery'])
        with self.assertRaises(witness.FixtureWitnessError):
            continuity.check_extension(self.floor, self.row(8, next_entry), self.pins, (foreign, next_entry))

    def test_rewound_floor_does_not_prove_freshness(self):
        # A caller that restores both copies can claim a stale floor is current.
        stale = self.row(4, self.entries[3])
        self.assertEqual(continuity.check_extension(stale, stale, self.pins, ()),
                         (4, stale['head']['S']))


if __name__ == '__main__':
    unittest.main()
