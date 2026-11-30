"""Decode one synthetic, independently pinned DynamoDB witness row.

This fixture helper is not a witness authority or recovery verifier. The caller
must authenticate the reader, use a strongly consistent read, verify the actual
table ARN and immutable TableId of *both* tables, and independently protect the
writer, pins, deployment and witness freshness. A copied or restored row can
pass this decoder. No network, state changes or release access occur here.
"""
from dataclasses import dataclass
import re
import uuid


class FixtureWitnessError(RuntimeError):
    """The synthetic witness or independently configured pins differ."""


@dataclass(frozen=True)
class WitnessPins:
    domain: str
    incarnation: str
    journal_arn: str
    journal_id: str
    witness_arn: str
    witness_id: str


_HEX = re.compile(r'[0-9a-f]{64}')
_ARN = re.compile(r'arn:aws:dynamodb:([a-z]{2}(?:-gov)?-[a-z]+-[0-9]+):([0-9]{12}):table/(issue-868-[A-Za-z0-9_.-]+)')


def _uuid(value):
    return type(value) is str and str(uuid.UUID(value)) == value


def decode_witness(row, pins):
    """Return ``(revision, head)`` for exactly pinned synthetic fixture data.

    Valid bytes do not prove the source, the actual table IDs, non-rollback,
    quiescence, or any external operation. Fail closed on malformed data.
    """
    try:
        if (type(pins) is not WitnessPins or type(pins.domain) is not str
                or not _HEX.fullmatch(pins.domain) or type(pins.incarnation) is not str
                or not _HEX.fullmatch(pins.incarnation)
                or type(pins.journal_arn) is not str or type(pins.witness_arn) is not str
                or not _uuid(pins.journal_id) or not _uuid(pins.witness_id)
                or pins.journal_id == pins.witness_id or pins.journal_arn == pins.witness_arn):
            raise ValueError('invalid pins')
        journal, witness = _ARN.fullmatch(pins.journal_arn), _ARN.fullmatch(pins.witness_arn)
        if journal is None or witness is None or journal.group(1, 2) != witness.group(1, 2):
            raise ValueError('invalid fixture ARN')
        names = {'pk', 'version', 'domain', 'incarnation', 'journal_arn', 'journal_id',
                 'witness_arn', 'witness_id', 'revision', 'head'}
        if type(row) is not dict or set(row) != names:
            raise ValueError('invalid row')
        strings = {key: row[key]['S'] for key in names - {'version', 'revision'}}
        if any(type(row[key]) is not dict or set(row[key]) != {'S'}
               or type(strings[key]) is not str for key in strings):
            raise ValueError('invalid string attribute')
        if (strings['pk'] != 'witness' or strings['domain'] != pins.domain
                or strings['incarnation'] != pins.incarnation or strings['journal_arn'] != pins.journal_arn
                or strings['journal_id'] != pins.journal_id or strings['witness_arn'] != pins.witness_arn
                or strings['witness_id'] != pins.witness_id or not _HEX.fullmatch(strings['head'])):
            raise ValueError('witness binding mismatch')
        if (row['version'] != {'N': '1'} or type(row['version']) is not dict
                or type(row['revision']) is not dict or set(row['revision']) != {'N'}
                or type(row['revision']['N']) is not str
                or not re.fullmatch(r'[1-9][0-9]{0,4}', row['revision']['N'])):
            raise ValueError('invalid number attribute')
        revision = int(row['revision']['N'])
        if revision > 10000:
            raise ValueError('invalid revision')
        return revision, strings['head']
    except Exception:
        raise FixtureWitnessError('Fixture witness unavailable or mismatched') from None
