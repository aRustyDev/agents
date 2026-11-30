import json
import os
from pathlib import Path
import sys
import types
import unittest
from unittest import mock


TEMPLATE = (Path(__file__).resolve().parents[1] / 'assets/release-protection/infrastructure/'
            'source-function-smoke.json')


class SourceFunctionSmokeTests(unittest.TestCase):
    def setUp(self):
        self.template = json.loads(TEMPLATE.read_text())
        self.resources = self.template['Resources']

    def test_isolated_empty_table_and_distinct_named_functions(self):
        table = self.resources['SmokeTable']['Properties']
        self.assertEqual(table['BillingMode'], 'PAY_PER_REQUEST')
        self.assertIs(table['DeletionProtectionEnabled'], False)
        self.assertIs(table['PointInTimeRecoverySpecification']['PointInTimeRecoveryEnabled'], False)
        self.assertNotIn('TableName', table)
        self.assertIn('DistinctFunctionNames', self.template['Rules'])
        self.assertEqual(set(self.template['Parameters']), {'GoodFunctionName', 'OtherFunctionName'})
        self.assertEqual({x['Type'] for x in self.resources.values()},
                         {'AWS::DynamoDB::Table', 'AWS::IAM::Role', 'AWS::Lambda::Function',
                          'AWS::Logs::LogGroup'})
        self.assertNotIn('DeletionPolicy', self.resources['SmokeTable'])
        for name in ('GoodLogGroup', 'OtherLogGroup'):
            self.assertNotIn('DeletionPolicy', self.resources[name])
            self.assertEqual(self.resources[name]['Properties']['RetentionInDays'], 1)

    def test_same_role_permits_only_pinned_function_table_read(self):
        good = self.resources['GoodFunction']['Properties']
        other = self.resources['OtherFunction']['Properties']
        self.assertEqual(good['Role'], {'Fn::GetAtt': ['SmokeRole', 'Arn']})
        self.assertEqual(good['Role'], other['Role'])
        self.assertEqual(good['FunctionName'], {'Ref': 'GoodFunctionName'})
        self.assertEqual(other['FunctionName'], {'Ref': 'OtherFunctionName'})
        self.assertEqual(good['Code'], other['Code'])
        self.assertEqual(good['Environment'], {'Variables': {'SYNTHETIC_TABLE': {'Ref': 'SmokeTable'}}})
        statements = self.resources['SmokeRole']['Properties']['Policies'][0]['PolicyDocument']['Statement']
        allow, write, deny = statements[:3]
        self.assertEqual((allow['Effect'], deny['Effect']), ('Allow', 'Deny'))
        self.assertEqual(allow['Action'], 'dynamodb:GetItem')
        self.assertEqual(write['Action'], 'dynamodb:PutItem')
        self.assertEqual(deny['Action'], ['dynamodb:GetItem', 'dynamodb:PutItem'])
        self.assertEqual(allow['Resource'], {'Fn::GetAtt': ['SmokeTable', 'Arn']})
        self.assertEqual(allow['Resource'], deny['Resource'])
        pinned = {'Fn::Sub': 'arn:${AWS::Partition}:lambda:${AWS::Region}:${AWS::AccountId}:function:${GoodFunctionName}'}
        self.assertEqual(allow['Condition'], {'ArnEquals': {'lambda:SourceFunctionArn': pinned}})
        self.assertEqual(write['Condition'], {'ArnEquals': {'lambda:SourceFunctionArn': pinned},
                                              'ForAnyValue:StringEquals': {'dynamodb:EnclosingOperation': ['TransactWriteItems']}})
        self.assertEqual(deny['Condition'], {'ArnNotEqualsIfExists': {'lambda:SourceFunctionArn': pinned}})
        self.assertTrue(all(not str(x).startswith('dynamodb:') for x in statements[3]['Action']))

    def test_handler_is_fixed_read_and_sanitizes_denial(self):
        source = self.resources['GoodFunction']['Properties']['Code']['ZipFile']
        calls, configs = [], []
        class Client:
            def __init__(self, read_error=None, write_error=None):
                self.read_error, self.write_error = read_error, write_error
            def get_item(self, **kwargs):
                calls.append(('read', kwargs))
                if self.read_error:
                    raise self.read_error
                return {}
            def transact_write_items(self, **kwargs):
                calls.append(('transaction', kwargs))
                if self.write_error:
                    raise self.write_error
                return {}
        class Denied(Exception):
            response = {'Error': {'Code': 'AccessDeniedException', 'Message': 'private details'}}
        class ConditionFailed(Exception):
            response = {'Error': {'Code': 'TransactionCanceledException'},
                        'CancellationReasons': [{'Code': 'ConditionalCheckFailed'}]}
        def make_client(service, **kwargs):
            configs.append((service, kwargs))
            return Client(write_error=ConditionFailed())
        module = types.SimpleNamespace(client=make_client)
        config = types.SimpleNamespace(Config=lambda **kwargs: kwargs)
        namespace = {}
        with mock.patch.dict(sys.modules, {'boto3': module, 'botocore': types.SimpleNamespace(config=config),
                                          'botocore.config': config}), mock.patch.dict(os.environ, {'SYNTHETIC_TABLE': 'fixture'}):
            exec(compile(source, 'index.py', 'exec'), namespace)
            self.assertEqual(namespace['handler']({'untrusted': 'ignored'}, None),
                             {'read': 'allowed', 'transaction': 'condition_failed'})
            self.assertEqual(configs, [('dynamodb', {'config': {'retries': {'mode': 'standard',
                                                                           'total_max_attempts': 1}}})])
            self.assertEqual(calls[0], ('read', {'TableName': 'fixture', 'Key': {'pk': {'S': 'synthetic'}},
                                                'ConsistentRead': True}))
            txn = calls[1][1]['TransactItems']
            self.assertEqual(len(txn), 1)
            self.assertEqual(txn[0]['Put']['ConditionExpression'],
                             'attribute_exists(#p) AND attribute_not_exists(#p)')
            module.client = lambda service, **kwargs: Client(Denied(), Denied())
            self.assertEqual(namespace['handler']({}, None), {'read': 'denied', 'transaction': 'denied'})
            module.client = lambda service, **kwargs: Client(RuntimeError('private details'), RuntimeError('private details'))
            self.assertEqual(namespace['handler']({}, None), {'read': 'error', 'transaction': 'indeterminate'})
            module.client = lambda service, **kwargs: Client()
            self.assertEqual(namespace['handler']({}, None), {'read': 'allowed', 'transaction': 'unexpected_success'})


if __name__ == '__main__':
    unittest.main()
