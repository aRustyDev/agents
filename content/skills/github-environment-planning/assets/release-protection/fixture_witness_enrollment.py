"""Offline-only one-time witness enrollment plan; performs no provider calls."""
import argparse
import base64
import hashlib
import json
import re

import experimental_dynamodb_journal as journal
import experimental_repository_reservation as reservation
import fixture_dynamo_witness as provider
import fixture_witnessed_journal as witness


class EnrollmentError(ValueError):
    pass


class _OfflineClient:
    def describe_table(self, **kwargs): raise EnrollmentError('Offline only')
    def get_item(self, **kwargs): raise EnrollmentError('Offline only')
    def update_item(self, **kwargs): raise EnrollmentError('Offline only')


def _table(value):
    if type(value) is not str:
        raise EnrollmentError('Invalid table')
    match = re.fullmatch(r'arn:aws:dynamodb:([a-z]{2}(?:-gov)?-[a-z]+-[0-9]+):([0-9]{12}):table/[A-Za-z0-9_.-]{3,255}', value)
    if match is None:
        raise EnrollmentError('Invalid table')
    return match.groups()


_DATA_ACTIONS = ['dynamodb:GetItem', 'dynamodb:BatchGetItem', 'dynamodb:Query', 'dynamodb:Scan',
    'dynamodb:PutItem', 'dynamodb:UpdateItem', 'dynamodb:DeleteItem', 'dynamodb:BatchWriteItem',
    'dynamodb:ConditionCheckItem', 'dynamodb:PartiQLSelect', 'dynamodb:PartiQLInsert',
    'dynamodb:PartiQLUpdate', 'dynamodb:PartiQLDelete', 'dynamodb:BulkPutItems']


def _journal_policies(table_arn, partition, runtime_role, readback_role):
    baseline = {'Version': '2012-10-17', 'Statement': [
        {'Sid': 'DenyNonServiceDataAccess', 'Effect': 'Deny', 'Principal': '*', 'Action': _DATA_ACTIONS,
         'Resource': '*', 'Condition': {'ArnNotEquals': {'aws:PrincipalArn': runtime_role}}},
        {'Sid': 'DenyBulkWritesForAllPrincipals', 'Effect': 'Deny', 'Principal': '*',
         'Action': 'dynamodb:BulkPutItems', 'Resource': '*'}]}
    temporary = json.loads(json.dumps(baseline))
    temporary['Statement'][0]['Condition']['ArnNotEquals']['aws:PrincipalArn'] = [runtime_role, readback_role]
    temporary['Statement'].extend([
        {'Sid': 'DenyReadbackNonRead', 'Effect': 'Deny', 'Principal': '*',
         'NotAction': ['dynamodb:GetItem', 'dynamodb:Query', 'dynamodb:DescribeTable'], 'Resource': '*',
         'Condition': {'ArnEquals': {'aws:PrincipalArn': readback_role}}},
        {'Sid': 'DenyReadbackOtherPartitions', 'Effect': 'Deny', 'Principal': '*',
         'Action': ['dynamodb:GetItem', 'dynamodb:Query'], 'Resource': '*',
         'Condition': {'ArnEquals': {'aws:PrincipalArn': readback_role},
                       'ForAnyValue:StringNotEquals': {'dynamodb:LeadingKeys': [partition]}}},
        {'Sid': 'DenyReadbackMissingPartition', 'Effect': 'Deny', 'Principal': '*',
         'Action': ['dynamodb:GetItem', 'dynamodb:Query'], 'Resource': '*',
         'Condition': {'ArnEquals': {'aws:PrincipalArn': readback_role},
                       'Null': {'dynamodb:LeadingKeys': 'true'}}}])
    reader = {'Version': '2012-10-17', 'Statement': [
        {'Sid': 'DescribeJournal', 'Effect': 'Allow', 'Action': ['dynamodb:DescribeTable'], 'Resource': table_arn},
        {'Sid': 'ReadExactJournalPartition', 'Effect': 'Allow', 'Action': ['dynamodb:GetItem', 'dynamodb:Query'],
         'Resource': table_arn, 'Condition': {'ForAllValues:StringEquals': {'dynamodb:LeadingKeys': [partition]},
                                               'Null': {'dynamodb:LeadingKeys': 'false'}}}]}
    return baseline, temporary, reader


def make_plan(*, origin, repository_id, incarnation, journal_arn, journal_table_id,
              witness_arn, witness_table_id, initializer_role_arn, journal_runtime_role_arn,
              journal_readback_role_arn):
    """Return inert review artifacts; caller must independently read existing genesis."""
    try:
        journal_region, journal_account = _table(journal_arn)
        witness_region, witness_account = _table(witness_arn)
        if journal_account == witness_account:
            raise EnrollmentError('Witness account must differ')
        if any(type(x) is not str or not re.fullmatch(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}', x)
               for x in (journal_table_id, witness_table_id)):
            raise EnrollmentError('Invalid table ID')
        if (type(initializer_role_arn) is not str or not re.fullmatch(
                rf'arn:aws:iam::{witness_account}:role/[A-Za-z0-9+=,.@_/-]{{1,512}}', initializer_role_arn)):
            raise EnrollmentError('Invalid initializer role')
        for role in (journal_runtime_role_arn, journal_readback_role_arn):
            if type(role) is not str or not re.fullmatch(rf'arn:aws:iam::{journal_account}:role/[A-Za-z0-9+=,.@_-]{{1,64}}', role):
                raise EnrollmentError('Invalid journal role')
        if journal_runtime_role_arn == journal_readback_role_arn:
            raise EnrollmentError('Readback role must differ')
        genesis = reservation.genesis_entry(origin, repository_id, incarnation)
        domain = reservation.domain_for_origin(origin)
        source = journal.DynamoJournal(_OfflineClient(), table_arn=journal_arn, table_id=journal_table_id,
            region=journal_region, incarnation=incarnation, domain=domain, repository_id=repository_id)
        pins = witness.Pins(f'{domain}:{repository_id}', incarnation,
                            f'{journal_arn}#{journal_table_id}', f'{witness_arn}#{witness_table_id}')
        target = provider.DynamoWitness(_OfflineClient(), table_arn=witness_arn, table_id=witness_table_id,
                                        region=witness_region, pins=pins)
        state = witness.WitnessState(pins, 'sealed', 1, witness.history_digest((genesis,)))
        item = {**target._key, 'state': {'S': provider._encode(state, pins)}}
        journal_head = {'pk': {'S': source._partition}, 'sk': {'S': 'head'}}
        journal_entry = {'pk': {'S': source._partition}, 'sk': {'S': journal._entry_key(0)}}
        leading_key = target._key['pk']['S']
        iam = {'Version': '2012-10-17', 'Statement': [
            {'Sid': 'DescribeExactWitness', 'Effect': 'Allow', 'Action': ['dynamodb:DescribeTable'], 'Resource': witness_arn},
            {'Sid': 'InitializeAndReadExactPartition', 'Effect': 'Allow',
             'Action': ['dynamodb:PutItem', 'dynamodb:GetItem'], 'Resource': witness_arn,
             'Condition': {'ForAllValues:StringEquals': {'dynamodb:LeadingKeys': [leading_key]},
                           'Null': {'dynamodb:LeadingKeys': 'false'}}}]}
        baseline, temporary, reader = _journal_policies(journal_arn, source._partition,
                                                       journal_runtime_role_arn, journal_readback_role_arn)
        return {
            'initializer_role_arn': initializer_role_arn,
            'journal_readback_role_arn': journal_readback_role_arn,
            'journal_readback_identity_policy': reader,
            'journal_resource_policy_expected': baseline,
            'journal_resource_policy_temporary': temporary,
            'journal_identity': {'table_arn': journal_arn, 'table_id': journal_table_id,
                                 'region': journal_region, 'revision': 1,
                                 'genesis_sha256': hashlib.sha256(genesis).hexdigest(),
                                 'history_digest': state.history_digest},
            'journal_head_read': {'TableName': journal_arn, 'Key': journal_head, 'ConsistentRead': True},
            'journal_head_expected': {**journal_head, 'revision': {'N': '1'}},
            'journal_genesis_read': {'TableName': journal_arn, 'Key': journal_entry, 'ConsistentRead': True},
            'journal_genesis_expected': {**journal_entry, 'data': {'B': base64.b64encode(genesis).decode('ascii')}},
            'journal_history_query': {'TableName': journal_arn, 'ConsistentRead': True,
                'KeyConditionExpression': '#pk = :pk AND begins_with(#sk, :entry)',
                'ExpressionAttributeNames': {'#pk': 'pk', '#sk': 'sk'},
                'ExpressionAttributeValues': {':pk': {'S': source._partition}, ':entry': {'S': 'entry#'}},
                'Limit': 2, 'ScanIndexForward': True},
            'journal_history_expected_count': 1,
            'witness_identity': {'table_arn': witness_arn, 'table_id': witness_table_id, 'region': witness_region},
            'put_item': {'TableName': witness_arn, 'Item': item,
                         'ConditionExpression': 'attribute_not_exists(#pk) AND attribute_not_exists(#sk)',
                         'ExpressionAttributeNames': {'#pk': 'pk', '#sk': 'sk'}},
            'readback': {'TableName': witness_arn, 'Key': target._key, 'ConsistentRead': True},
            'readback_expected': item,
            'initializer_identity_policy': iam,
        }
    except Exception:
        raise EnrollmentError('Invalid witness enrollment pins') from None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--origin', required=True)
    parser.add_argument('--repository-id', required=True, type=int)
    parser.add_argument('--incarnation', required=True)
    parser.add_argument('--journal-arn', required=True)
    parser.add_argument('--journal-table-id', required=True)
    parser.add_argument('--witness-arn', required=True)
    parser.add_argument('--witness-table-id', required=True)
    parser.add_argument('--initializer-role-arn', required=True)
    parser.add_argument('--journal-runtime-role-arn', required=True)
    parser.add_argument('--journal-readback-role-arn', required=True)
    args = vars(parser.parse_args())
    print(json.dumps(make_plan(**args), sort_keys=True, separators=(',', ':'), ensure_ascii=True))


if __name__ == '__main__':
    main()
