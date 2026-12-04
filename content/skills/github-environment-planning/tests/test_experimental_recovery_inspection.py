import hashlib
import json
import unittest
from dataclasses import replace

import test_recovery_attestation as fixture
import experimental_checkpoint as checkpoint
import experimental_blob_authority as blob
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
        prior = None
        for i in range(8):
            if i == 7:
                record = self.f.intent
            elif i % 2:
                record = checkpoint.Record(self.f.domain, i, 'intent', 'd' * 64,
                                           f'{i:032x}', self.f.intent.target)
            else:
                record = checkpoint.Record(self.f.domain, i, 'settled', 'd' * 64)
            recovery = None
            if prior is not None and prior.phase == 'intent':
                recovery = {'outcome': 'applied', 'evidence_digest': 'f' * 64,
                            'intent_operation': prior.operation,
                            'repository_id': prior.target.repository_id,
                            'intent_digest': hashlib.sha256(blob._encode(prior)).hexdigest()}
            raw = history._entry(i, previous, record, recovery)
            entries.append(raw)
            previous = hashlib.sha256(raw).hexdigest()
            prior = record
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

    def test_rehashed_and_resigned_illegal_prior_histories_are_rejected(self):
        # This is stronger than a corrupted-hash test: the entire altered chain
        # is internally hash-consistent and its report has a valid signature.
        for mutation in ('generation', 'domain', 'intent_snapshot', 'settlement_commitment'):
            with self.subTest(mutation=mutation):
                chain = [json.loads(raw) for raw in self.entries]
                if mutation == 'settlement_commitment':
                    chain[2]['recovery']['intent_operation'] = '0' * 32
                else:
                    index = 1 if mutation == 'intent_snapshot' else 2
                    record = json.loads(chain[index]['record'])
                    if mutation == 'generation': record['generation'] = 9
                    elif mutation == 'domain': record['domain'] = '0' * 64
                    else: record['digest'] = '0' * 64
                    chain[index]['record'] = attestation._canonical(record).decode('ascii')
                previous = '0' * 64
                entries = []
                for item in chain:
                    item['previous'] = previous
                    raw = attestation._canonical(item)
                    entries.append(raw)
                    previous = hashlib.sha256(raw).hexdigest()
                report_doc = json.loads(self.report)
                report_doc['history_head'] = previous
                report = attestation._canonical(report_doc)
                statement = {**self.f.statement,
                             'report_digest': hashlib.sha256(inspection.REPORT_DOMAIN + report).hexdigest()}
                evidence = self.f.envelope(statement)
                with self.assertRaises(inspection.InspectionError):
                    inspection.inspect(self.f.parser, self.f.intent, self.f.snapshot, 'applied',
                                       evidence, report, authority_incarnation=self.incarnation,
                                       witness_revision=len(entries), witness_head=previous, entries=tuple(entries))

    def test_well_formed_commitment_does_not_prove_historical_evidence(self):
        # An authentic, freshly witnessed history can still contain a claim
        # whose referenced evidence does not exist. A digest is not evidence.
        chain = [json.loads(raw) for raw in self.entries]
        chain[2]['recovery']['evidence_digest'] = '0' * 64
        previous, entries = '0' * 64, []
        for item in chain:
            item['previous'] = previous
            raw = attestation._canonical(item)
            entries.append(raw)
            previous = hashlib.sha256(raw).hexdigest()
        report_doc = json.loads(self.report)
        report_doc['history_head'] = previous
        report = attestation._canonical(report_doc)
        statement = {**self.f.statement,
                     'report_digest': hashlib.sha256(inspection.REPORT_DOMAIN + report).hexdigest()}
        result = inspection.inspect(self.f.parser, self.f.intent, self.f.snapshot, 'applied',
                                    self.f.envelope(statement), report,
                                    authority_incarnation=self.incarnation, witness_revision=len(entries),
                                    witness_head=previous, entries=tuple(entries))
        self.assertEqual(result.intent_digest, self.f.statement['intent_digest'])


if __name__ == '__main__':
    unittest.main()
