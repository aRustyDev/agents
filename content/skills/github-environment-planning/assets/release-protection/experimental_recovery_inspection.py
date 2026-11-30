"""Offline fixture inspection of a signed recovery report and a pinned history.

This is NOT a recovery verifier and deliberately has no ``verify`` method.
The witness, its freshness, key custody, report truth, external settlement,
writer exclusion and quiescence must be established independently. Matching a
head from an attacker-controlled or restored witness proves no continuity.
Do not connect this helper to a host or use it to authorize a release.
"""
import hashlib
import json
import re

import experimental_blob_authority as blob
import recovery_attestation as attestation

REPORT_DOMAIN = b'issue-868/fixture-recovery-report/v1\0'
_HEX = re.compile(r'[0-9a-f]{64}')


class InspectionError(RuntimeError):
    """The fixture report or externally pinned witness does not match."""


def inspect(parser, intent, snapshot_digest, outcome, evidence, report, *,
            authority_incarnation, witness_revision, witness_head, entries):
    """Check bindings only; a successful return does not authorize recovery.

    ``authority_incarnation``, ``witness_revision`` and ``witness_head`` must
    come from a separately protected, independently current source. ``entries``
    are independently fetched fixture bytes. The checks validate the modeled
    transition and recovery-commitment structure, not the truth of evidence.
    """
    try:
        if (type(parser) is not attestation.RecoveryAttestationParser
                or type(report) is not bytes or not 0 < len(report) <= 8192
                or type(authority_incarnation) is not str or not _HEX.fullmatch(authority_incarnation)
                or type(witness_head) is not str or not _HEX.fullmatch(witness_head)
                or type(witness_revision) is not int or not 1 <= witness_revision <= 10000
                or type(entries) is not tuple or len(entries) != witness_revision):
            raise ValueError('invalid fixture inputs')
        assertion = parser.validate(intent, snapshot_digest, outcome, evidence)
        if hashlib.sha256(REPORT_DOMAIN + report).hexdigest() != assertion.report_digest:
            raise ValueError('report digest mismatch')
        document = json.loads(report, object_pairs_hook=attestation._unique,
                              parse_constant=lambda _: (_ for _ in ()).throw(ValueError('invalid constant')))
        expected = {'version': 1, 'intent_digest': assertion.intent_digest,
                    'snapshot_digest': snapshot_digest, 'outcome': outcome,
                    'authority_incarnation': authority_incarnation,
                    'history_revision': witness_revision, 'history_head': witness_head}
        if (type(document) is not dict or document != expected
                or type(document['version']) is not int or type(document['history_revision']) is not int
                or attestation._canonical(document) != report):
            raise ValueError('report binding mismatch')
        previous = '0' * 64
        prior = None
        for sequence, raw in enumerate(entries):
            if type(raw) is not bytes or not 0 < len(raw) <= 2048:
                raise ValueError('invalid history bytes')
            item = json.loads(raw, object_pairs_hook=attestation._unique,
                              parse_constant=lambda _: (_ for _ in ()).throw(ValueError('invalid constant')))
            if (type(item) is not dict or set(item) != {'version', 'sequence', 'previous', 'record', 'recovery'}
                    or type(item['version']) is not int or item['version'] != 2
                    or type(item['sequence']) is not int or item['sequence'] != sequence
                    or item['previous'] != previous or type(item['record']) is not str
                    or attestation._canonical(item) != raw):
                raise ValueError('invalid history framing')
            record = blob._decode(item['record'].encode('ascii'))
            if (record.generation != sequence or record.domain != intent.domain
                    or (record.phase == 'intent' and record.target.repository_id != intent.target.repository_id)):
                raise ValueError('invalid historical record')
            if prior is None:
                if record.phase != 'settled' or item['recovery'] is not None:
                    raise ValueError('invalid genesis')
            elif prior.phase == 'settled':
                if record.phase != 'intent' or record.digest != prior.digest or item['recovery'] is not None:
                    raise ValueError('invalid intent transition')
            else:
                recovery = item['recovery']
                if (record.phase != 'settled' or type(recovery) is not dict
                        or set(recovery) != {'outcome', 'evidence_digest', 'intent_operation',
                                             'repository_id', 'intent_digest'}
                        or recovery['outcome'] not in ('applied', 'not_applied')
                        or type(recovery['evidence_digest']) is not str
                        or not _HEX.fullmatch(recovery['evidence_digest'])
                        or recovery['intent_operation'] != prior.operation
                        or type(recovery['repository_id']) is not int
                        or recovery['repository_id'] != prior.target.repository_id
                        or recovery['intent_digest'] != hashlib.sha256(blob._encode(prior)).hexdigest()):
                    raise ValueError('invalid settlement commitment')
            prior = record
            previous = hashlib.sha256(raw).hexdigest()
        if (previous != witness_head or item['record'] != blob._encode(intent).decode('ascii')
                or item['recovery'] is not None or intent.generation != witness_revision - 1):
            raise ValueError('current intent or witness mismatch')
        return assertion
    except Exception:
        raise InspectionError('Fixture recovery inspection rejected') from None
