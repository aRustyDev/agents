#!/usr/bin/env python3
"""Create synthetic seed transaction and review pins without contacting AWS."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import experimental_blob_authority as blob
import experimental_checkpoint as checkpoint
import experimental_dynamodb_journal as dynamo
import experimental_history_authority as history


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('table-arn', 'table-id', 'region', 'output'):
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args()
    if not args.table_arn.split('/')[-1].startswith('issue-868-disposable-'):
        parser.error('table name must start issue-868-disposable-')

    domain = '1' * 64
    snapshot_digest = '2' * 64
    incarnation = '4' * 64
    journal = dynamo.DynamoJournal(
        None, table_arn=args.table_arn, table_id=args.table_id, region=args.region,
        incarnation=incarnation, domain=domain, repository_id=868,
    )
    genesis = checkpoint.Record(domain, 0, 'settled', snapshot_digest)
    target = checkpoint.Target('preflight', 868, 'preflight', 'submit')
    intent = checkpoint.Record(domain, 1, 'intent', snapshot_digest, '3' * 32, target)
    genesis_entry = history.enrollment_entry(genesis)
    intent_entry = history._entry(1, hashlib.sha256(genesis_entry).hexdigest(), intent)
    entries = (genesis_entry, intent_entry)

    items = [dict(journal._key('head'), revision={'N': '2'})]
    for index, entry in enumerate(entries):
        items.append(dict(journal._key(dynamo._entry_key(index)),
                          data={'B': base64.b64encode(entry).decode('ascii')}))
    transaction = {'TransactItems': [
        {'Put': {'TableName': args.table_arn, 'Item': item,
                 'ConditionExpression': 'attribute_not_exists(pk) AND attribute_not_exists(sk)'}}
        for item in items
    ]}
    pins = {
        'domain': domain, 'repository_id': 868, 'authority_incarnation': incarnation,
        'witness_revision': 2, 'witness_head': hashlib.sha256(intent_entry).hexdigest(),
        'snapshot_digest': snapshot_digest,
    }

    # This valid offline continuation is newer than the seeded live table.
    recovery = {
        'outcome': 'not_applied', 'evidence_digest': '5' * 64,
        'intent_operation': intent.operation, 'repository_id': 868,
        'intent_digest': hashlib.sha256(blob._encode(intent)).hexdigest(),
    }
    settled = checkpoint.Record(domain, 2, 'settled', snapshot_digest)
    settled_entry = history._entry(2, hashlib.sha256(intent_entry).hexdigest(), settled, recovery)
    newer_intent = checkpoint.Record(domain, 3, 'intent', snapshot_digest, '6' * 32, target)
    newer_entry = history._entry(3, hashlib.sha256(settled_entry).hexdigest(), newer_intent)
    newer_pins = dict(pins, witness_revision=4, witness_head=hashlib.sha256(newer_entry).hexdigest())

    output = Path(args.output)
    output.mkdir(mode=0o700)
    artifacts = {
        'transaction.json': transaction,
        'pins.json': pins,
        'history-entries.json': [entry.decode('ascii') for entry in entries],
        'newer-pins.json': newer_pins,
        'newer-entries.json': [entry.decode('ascii') for entry in (*entries, settled_entry, newer_entry)],
    }
    for name, value in artifacts.items():
        (output / name).write_text(json.dumps(value, sort_keys=True, separators=(',', ':')))
    (output / 'intent.json').write_bytes(blob._encode(intent))
    (output / 'newer-intent.json').write_bytes(blob._encode(newer_intent))


if __name__ == '__main__':
    main()
