"""Fixture counterexamples for separate recovery witnesses, not an authority.

The local witness below is deliberately modeled as separately retained state.
No test proves independently administered storage, witness freshness, or that a
remote request has settled. A caller must independently pin the actual table
identity before supplying witness values to the fixture inspector.
"""
import hashlib
import json
import unittest
from dataclasses import replace

import test_experimental_recovery_inspection as fixture
import test_recovery_attestation as signed_fixture
import experimental_blob_authority as blob
import experimental_history_authority as history
import experimental_recovery_inspection as inspection
import experimental_fixture_witness as witness_decoder
import recovery_attestation as attestation


class FixtureWitnessDecoderTests(unittest.TestCase):
    def setUp(self):
        self.pins = witness_decoder.WitnessPins(
            'a' * 64, 'b' * 64,
            'arn:aws:dynamodb:us-east-1:123456789012:table/issue-868-journal',
            'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa',
            'arn:aws:dynamodb:us-east-1:123456789012:table/issue-868-witness',
            'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb')
        self.row = {'pk': {'S': 'witness'}, 'version': {'N': '1'},
                    'domain': {'S': self.pins.domain}, 'incarnation': {'S': self.pins.incarnation},
                    'journal_arn': {'S': self.pins.journal_arn}, 'journal_id': {'S': self.pins.journal_id},
                    'witness_arn': {'S': self.pins.witness_arn}, 'witness_id': {'S': self.pins.witness_id},
                    'revision': {'N': '2'}, 'head': {'S': 'c' * 64}}

    def test_exact_synthetic_row(self):
        self.assertEqual(witness_decoder.decode_witness(self.row, self.pins), (2, 'c' * 64))
        self.assertFalse(hasattr(witness_decoder, 'verify'))

    def test_replacement_or_cross_incarnation_rejected(self):
        for field, value in (('journal_id', 'cccccccc-cccc-4ccc-8ccc-cccccccccccc'),
                             ('witness_id', 'cccccccc-cccc-4ccc-8ccc-cccccccccccc'),
                             ('journal_arn', self.pins.journal_arn + '-replacement'),
                             ('witness_arn', self.pins.witness_arn + '-replacement'),
                             ('incarnation', 'f' * 64), ('domain', 'f' * 64)):
            with self.subTest(field=field), self.assertRaises(witness_decoder.FixtureWitnessError):
                witness_decoder.decode_witness(self.row, replace(self.pins, **{field: value}))

    def test_malformed_and_extra_attributes_are_rejected(self):
        for change in ({'revision': {'N': '02'}}, {'revision': {'N': '10001'}},
                       {'revision': {'S': '2'}}, {'version': {'N': '1.0'}},
                       {'head': {'S': 'A' * 64}}, {'pk': {'S': 'other'}},
                       {'extra': {'S': 'unapproved'}}, {'domain': {'S': self.pins.domain, 'N': '1'}}):
            with self.subTest(change=change), self.assertRaises(witness_decoder.FixtureWitnessError):
                witness_decoder.decode_witness({**self.row, **change}, self.pins)

    def test_pins_must_name_distinct_fixture_tables(self):
        bad = (replace(self.pins, witness_id=self.pins.journal_id),
               replace(self.pins, witness_arn=self.pins.journal_arn),
               replace(self.pins, journal_arn=self.pins.journal_arn.replace('issue-868-', 'unrelated-')),
               replace(self.pins, witness_arn=self.pins.witness_arn.replace('us-east-1', 'us-west-2')))
        for pins in bad:
            with self.subTest(pins=pins), self.assertRaises(witness_decoder.FixtureWitnessError):
                witness_decoder.decode_witness(self.row, pins)


class IndependentWitnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        signed_fixture.RecoveryAssertionTests.setUpClass()

    @classmethod
    def tearDownClass(cls):
        signed_fixture.RecoveryAssertionTests.doClassCleanups()

    def setUp(self):
        self.sample = fixture.RecoveryInspectionTests('test_matching_report_and_independent_head_are_only_an_inspection')
        self.sample.setUp()
        self.signed = self.sample.f
        # Simulated witness storage does not alias the journal's list, so a
        # journal-only restore leaves the independent fixture witness intact.
        self.journal = list(self.sample.entries)
        self.witness = (self.sample.incarnation, len(self.journal), self.sample.head)

    def inspect(self, entries, intent, witness):
        incarnation, revision, head = witness
        actual_head = hashlib.sha256(entries[-1]).hexdigest()
        report = attestation._canonical({
            'version': 1,
            'intent_digest': hashlib.sha256(blob._encode(intent)).hexdigest(),
            'snapshot_digest': self.signed.snapshot,
            'outcome': 'applied',
            'authority_incarnation': self.sample.incarnation,
            'history_revision': len(entries),
            'history_head': actual_head,
        })
        statement = {**self.signed.statement, 'generation': intent.generation,
                     'operation': intent.operation,
                     'intent_digest': hashlib.sha256(blob._encode(intent)).hexdigest(),
                     'report_digest': hashlib.sha256(inspection.REPORT_DOMAIN + report).hexdigest()}
        return inspection.inspect(self.signed.parser, intent, self.signed.snapshot, 'applied',
                                  self.signed.envelope(statement), report,
                                  authority_incarnation=incarnation, witness_revision=revision,
                                  witness_head=head, entries=tuple(entries))

    def test_journal_only_rollback_rejected_against_preserved_witness(self):
        self.assertEqual(self.inspect(self.journal, self.signed.intent, self.witness).intent_digest,
                         self.signed.statement['intent_digest'])
        self.journal = self.journal[:6]
        prior = blob._decode(json.loads(self.journal[-1])['record'].encode('ascii'))
        with self.assertRaises(inspection.InspectionError):
            self.inspect(self.journal, prior, self.witness)

    def test_equal_revision_fork_rejected_against_preserved_head(self):
        changed = replace(self.signed.intent,
                          target=replace(self.signed.intent.target, attempt=2))
        fork = list(self.journal)
        previous = hashlib.sha256(fork[-2]).hexdigest()
        fork[-1] = history._entry(len(fork) - 1, previous, changed)
        with self.assertRaises(inspection.InspectionError):
            self.inspect(fork, changed, self.witness)

    def test_restoring_both_witness_and_journal_defeats_fixture_check(self):
        # A copied or rolled-back witness cannot attest its own freshness.
        self.journal = self.journal[:6]
        prior = blob._decode(json.loads(self.journal[-1])['record'].encode('ascii'))
        restored = (self.sample.incarnation, len(self.journal),
                    hashlib.sha256(self.journal[-1]).hexdigest())
        self.assertEqual(self.inspect(self.journal, prior, restored).intent_digest,
                         hashlib.sha256(blob._encode(prior)).hexdigest())

    def test_identical_bytes_do_not_establish_physical_journal_identity(self):
        # The inspector only sees bytes and witness values; a copied table is
        # indistinguishable unless its ARN and table ID are checked externally.
        copied_table = list(self.journal)
        self.assertEqual(self.inspect(copied_table, self.signed.intent, self.witness),
                         self.inspect(self.journal, self.signed.intent, self.witness))


if __name__ == '__main__':
    unittest.main()
