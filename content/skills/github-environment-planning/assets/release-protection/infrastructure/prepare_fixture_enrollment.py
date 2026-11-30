#!/usr/bin/env python3
"""Prepare inert files for independently reviewed *synthetic fixture* enrollment.

This script does not call AWS, change a policy, initialize a table, or authorize
release access. An operator must independently verify the account, table ID,
both roles and current resource-policy revision, and must remove and verify the
temporary initializer exception before any fixture endpoint is enabled.
"""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import experimental_checkpoint as checkpoint
import experimental_dynamodb_journal as dynamo
import experimental_history_authority as history


def prepare(*, table_arn, table_id, region, incarnation, domain, repository_id,
            snapshot_digest, runtime_role, initializer_role, installed_policy):
    """Return a temporary policy and one conditional genesis transaction.

    The transaction must be submitted once using only a fixture initializer
    role with an independently reviewed identity policy limited to this table
    and transaction operation. Permission to write is not proof of integrity.
    A lost response is ambiguous and must not trigger an automatic retry.
    """
    role_pattern = re.compile(r'arn:aws:iam::([0-9]{12}):role/[A-Za-z0-9+=,.@_/-]{1,128}')
    table = re.fullmatch(r'arn:aws:dynamodb:([a-z0-9-]+):([0-9]{12}):table/[A-Za-z0-9_.-]{3,255}', table_arn)
    roles = [role_pattern.fullmatch(x) if type(x) is str else None for x in (runtime_role, initializer_role)]
    if (not table or table.group(1) != region or any(x is None or x.group(1) != table.group(2) for x in roles)
            or runtime_role == initializer_role
            or type(snapshot_digest) is not str or not re.fullmatch(r'[0-9a-f]{64}', snapshot_digest)):
        raise ValueError('Invalid fixture identities')
    journal = dynamo.DynamoJournal(None, table_arn=table_arn, table_id=table_id, region=region,
                                   incarnation=incarnation, domain=domain, repository_id=repository_id)
    if type(installed_policy) is not dict or set(installed_policy) != {'Version', 'Statement'}:
        raise ValueError('Unexpected installed policy')
    if installed_policy['Version'] != '2012-10-17' or type(installed_policy['Statement']) is not list:
        raise ValueError('Unexpected installed policy')
    statements = installed_policy['Statement']
    if len(statements) != 2 or {x.get('Sid') for x in statements if type(x) is dict} != {
            'DenyNonServiceDataAccess', 'DenyBulkWritesForAllPrincipals'}:
        raise ValueError('Unexpected installed policy statements')
    expected_actions = {'dynamodb:GetItem', 'dynamodb:BatchGetItem', 'dynamodb:Query', 'dynamodb:Scan',
                        'dynamodb:PutItem', 'dynamodb:UpdateItem', 'dynamodb:DeleteItem',
                        'dynamodb:BatchWriteItem', 'dynamodb:ConditionCheckItem', 'dynamodb:PartiQLSelect',
                        'dynamodb:PartiQLInsert', 'dynamodb:PartiQLUpdate', 'dynamodb:PartiQLDelete',
                        'dynamodb:BulkPutItems'}
    data = next(x for x in statements if x['Sid'] == 'DenyNonServiceDataAccess')
    bulk = next(x for x in statements if x['Sid'] == 'DenyBulkWritesForAllPrincipals')
    if (set(data) != {'Sid', 'Effect', 'Principal', 'Action', 'Resource', 'Condition'}
            or data['Effect'] != 'Deny' or data['Principal'] != '*' or data['Resource'] != '*'
            or type(data['Action']) is not list or set(data['Action']) != expected_actions
            or len(data['Action']) != len(expected_actions)
            or data['Condition'] != {'ArnNotEquals': {'aws:PrincipalArn': runtime_role}}
            or bulk != {'Sid': 'DenyBulkWritesForAllPrincipals', 'Effect': 'Deny',
                        'Principal': '*', 'Action': 'dynamodb:BulkPutItems', 'Resource': '*'}):
        raise ValueError('Installed policy does not match the reviewed fixture baseline')
    temporary = json.loads(json.dumps(installed_policy))
    temporary_data = next(x for x in temporary['Statement'] if x['Sid'] == 'DenyNonServiceDataAccess')
    temporary_data['Condition']['ArnNotEquals']['aws:PrincipalArn'] = [runtime_role, initializer_role]
    genesis = history.enrollment_entry(checkpoint.Record(domain, 0, 'settled', snapshot_digest))
    put_condition = {'ConditionExpression': 'attribute_not_exists(#pk) AND attribute_not_exists(#sk)',
                     'ExpressionAttributeNames': {'#pk': 'pk', '#sk': 'sk'}}
    partition = journal._partition
    head = {'pk': {'S': partition}, 'sk': {'S': 'head'}, 'revision': {'N': '1'}}
    entry = {'pk': {'S': partition}, 'sk': {'S': dynamo._entry_key(0)},
             'data': {'B': base64.b64encode(genesis).decode('ascii')}}
    transaction = {'TransactItems': [{'Put': {'TableName': table_arn, 'Item': head, **put_condition}},
                                    {'Put': {'TableName': table_arn, 'Item': entry, **put_condition}}]}
    identity_policy = {'Version': '2012-10-17', 'Statement': [{'Effect': 'Allow', 'Action': 'dynamodb:PutItem',
                        'Resource': table_arn, 'Condition': {'ForAllValues:StringEquals': {
                            'dynamodb:LeadingKeys': [partition]},
                            'Null': {'dynamodb:LeadingKeys': 'false'},
                            'StringEquals': {'dynamodb:EnclosingOperation': 'TransactWriteItems'}}}]}
    # This request is intentionally unsatisfiable regardless of table state.
    # It lets a reviewer distinguish a resource-policy access denial from a
    # conditional failure after restoration without writing a probe item.
    denied_probe = {'TransactItems': [{'Put': {'TableName': table_arn,
        'Item': {'pk': {'S': partition}, 'sk': {'S': 'fixture-deny-probe'}},
        'ConditionExpression': 'attribute_exists(#pk) AND attribute_not_exists(#pk)',
        'ExpressionAttributeNames': {'#pk': 'pk'}}}]}
    return temporary, transaction, identity_policy, denied_probe


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ('table-arn', 'table-id', 'region', 'incarnation', 'domain', 'snapshot-digest',
                 'runtime-role', 'initializer-role', 'installed-policy', 'output-directory'):
        parser.add_argument('--' + flag, required=True)
    parser.add_argument('--repository-id', required=True, type=int)
    args = parser.parse_args()
    data = json.loads(Path(args.installed_policy).read_text())
    temporary, transaction, identity, denied_probe = prepare(table_arn=args.table_arn, table_id=args.table_id,
        region=args.region, incarnation=args.incarnation, domain=args.domain, repository_id=args.repository_id,
        snapshot_digest=args.snapshot_digest, runtime_role=args.runtime_role,
        initializer_role=args.initializer_role, installed_policy=data)
    out = Path(args.output_directory)
    out.mkdir(mode=0o700)
    values = {'original-policy.json': data, 'temporary-policy.json': temporary,
              'genesis-transaction.json': transaction, 'initializer-identity-policy.json': identity,
              'denied-probe-transaction.json': denied_probe}
    hashes = {}
    for name, obj in values.items():
        encoded = (json.dumps(obj, sort_keys=True, separators=(',', ':')) + '\n').encode('ascii')
        fd = os.open(out / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'wb') as stream:
            stream.write(encoded)
        hashes[name] = hashlib.sha256(encoded).hexdigest()
    print(json.dumps({'files': hashes, 'status': 'prepared-only; no AWS action performed'}, sort_keys=True))


if __name__ == '__main__':
    main()
