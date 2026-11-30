import hashlib
import json
import unittest
from dataclasses import replace

import test_recovery_attestation as fixture
import experimental_checkpoint as checkpoint
import experimental_history_authority as history
import experimental_recovery_inspection as inspection
import recovery_attestation as attestation


class RecoveryInspectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.RecoveryAssertionTests.setUpClass()

    @classmethod
    def tearDownClass(cls):
        fixture.RecoveryAssertionTests.doClassCleanups()

    def setUp(self):
        self.f = fixture.RecoveryAssertionTests('test_signature_and_exact_recovery_context')
        self.f.setUp()
        self.incarnation = '1' * 64
        previous = '0' * 64
        entries = []
        for i in range(8):
            if i == 7:
                record = self.f.intent
            elif i % 2:
                record = checkpoint.Record(self.f.domain, i, 'intent', 'd' * 64,
                                           f'{i:032x}', self.f.intent.target)
            else:
                record = checkpoint.Record(self.f.domain, i, 'settled', 'd' * 64)
            raw = history._entry(i, previous, record)
            entries.append(raw)
            previous = hashlib.sha256(raw).hexdigest()
        self.entries, self.head = tuple(entries), previous
        self.report = attestation._canonical({'version': 1,
            'intent_digest': self.f.statement['intent_digest'],
            'snapshot_digest': self.f.snapshot, 'outcome': 'applied',
            'authority_incarnation': self.incarnation, 'history_revision': len(entries),
            'history_head': self.head})
        self.f.statement['report_digest'] = hashlib.sha256(inspection.REPORT_DOMAIN + self.report).hexdigest()
        self.evidence = self.f.envelope()

    def inspect(self, **kwargs):
        options = {'authority_incarnation': self.incarnation, 'witness_revision': len(self.entries),
                   'witness_head': self.head, 'entries': self.entries}
        options.update(kwargs)
        return inspection.inspect(self.f.parser, self.f.intent, self.f.snapshot, 'applied',
                                  self.evidence, self.report, **options)

    def test_matching_report_and_independent_head_are_only_an_inspection(self):
        self.assertEqual(self.inspect().intent_digest, self.f.statement['intent_digest'])
        self.assertFalse(hasattr(inspection, 'verify'))
        # A restored or fabricated matching witness is indistinguishable: this
        # helper cannot establish independent freshness or external settlement.
        self.assertEqual(self.inspect(), self.inspect())

    def test_changed_report_and_cross_incarnation_or_head_replay_are_denied(self):
        for update in ({'authority_incarnation': '2' * 64}, {'witness_head': '3' * 64},
                       {'witness_revision': len(self.entries) - 1},
                       {'entries': self.entries[:-1] + (self.entries[-1] + b' ',)}):
            with self.subTest(update=update), self.assertRaises(inspection.InspectionError):
                self.inspect(**update)
        changed = json.loads(self.report)
        changed['authority_incarnation'] = '2' * 64
        with self.assertRaises(inspection.InspectionError):
            inspection.inspect(self.f.parser, self.f.intent, self.f.snapshot, 'applied', self.evidence,
                               attestation._canonical(changed), authority_incarnation=self.incarnation,
                               witness_revision=len(self.entries), witness_head=self.head, entries=self.entries)
        with self.assertRaises(inspection.InspectionError):
            inspection.inspect(self.f.parser, self.f.intent, self.f.snapshot, 'applied', self.f.envelope(), b'',
                               authority_incarnation=self.incarnation, witness_revision=len(self.entries),
                               witness_head=self.head, entries=self.entries)

    def test_signed_report_cannot_cross_target_or_witness(self):
        changed_intent = replace(self.f.intent, target=replace(self.f.intent.target, attempt=2))
        with self.assertRaises(inspection.InspectionError):
            inspection.inspect(self.f.parser, changed_intent, self.f.snapshot, 'applied', self.evidence,
                               self.report, authority_incarnation=self.incarnation,
                               witness_revision=len(self.entries), witness_head=self.head, entries=self.entries)
        # Re-signing a report with a different incarnation does not match the
        # independently pinned authority even though the signature is valid.
        changed = json.loads(self.report)
        changed['authority_incarnation'] = '2' * 64
        report = attestation._canonical(changed)
        statement = {**self.f.statement, 'report_digest': hashlib.sha256(inspection.REPORT_DOMAIN + report).hexdigest()}
        with self.assertRaises(inspection.InspectionError):
            inspection.inspect(self.f.parser, self.f.intent, self.f.snapshot, 'applied', self.f.envelope(statement),
                               report, authority_incarnation=self.incarnation, witness_revision=len(self.entries),
                               witness_head=self.head, entries=self.entries)


if __name__ == '__main__':
    unittest.main()
