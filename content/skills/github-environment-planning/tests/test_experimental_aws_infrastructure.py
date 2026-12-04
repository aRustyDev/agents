"""Offline checks for disabled fixture templates; not AWS IAM qualification."""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1] / 'assets/release-protection/infrastructure'


def load(name):
    return json.loads((ROOT / name).read_text())


class InfrastructureTests(unittest.TestCase):
    def test_runtime_is_disabled_and_uses_hard_deny_handler(self):
        resources = load('journal-runtime-disabled.json')['Resources']
        self.assertTrue(resources['Api']['Properties']['DisableExecuteApiEndpoint'])
        function = resources['Function']['Properties']
        self.assertEqual(function['ReservedConcurrentExecutions'], 0)
        self.assertEqual(function['Handler'], 'experimental_aws_ingress.lambda_handler')
        self.assertEqual(function['Code']['S3ObjectVersion'], {'Ref': 'ArtifactVersion'})
        methods = [item['Properties'] for item in resources.values() if item['Type'] == 'AWS::ApiGateway::Method']
        self.assertEqual(len(methods), 3)
        self.assertTrue(all(method['AuthorizationType'] == 'AWS_IAM' for method in methods))
        self.assertEqual({item['Properties']['PathPart'] for item in resources.values()
                          if item['Type'] == 'AWS::ApiGateway::Resource'},
                         {'v1', 'head', 'history', 'intents'})

    def test_table_access_requires_service_principal_and_transactions(self):
        table = load('journal-foundation.json')['Resources']['JournalTable']
        self.assertEqual(table['DeletionPolicy'], 'Retain')
        self.assertTrue(table['Properties']['DeletionProtectionEnabled'])
        policy = table['Properties']['ResourcePolicy']['PolicyDocument']['Statement']
        scoped = next(statement for statement in policy if statement['Sid'] == 'DenyNonServiceDataAccess')
        self.assertEqual(scoped['Effect'], 'Deny')
        self.assertIn('dynamodb:UpdateItem', scoped['Action'])
        self.assertIn('dynamodb:PutItem', scoped['Action'])
        self.assertIn('dynamodb:PartiQLInsert', scoped['Action'])
        self.assertIn('aws:PrincipalArn', scoped['Condition']['ArnNotEquals'])
        bulk = next(statement for statement in policy if statement['Sid'] == 'DenyBulkWritesForAllPrincipals')
        self.assertEqual((bulk['Effect'], bulk['Principal'], bulk['Action']),
                         ('Deny', '*', 'dynamodb:BulkPutItems'))
        self.assertNotIn('Condition', bulk)
        role = load('journal-runtime-disabled.json')['Resources']['RuntimeRole']['Properties']
        statements = role['Policies'][0]['PolicyDocument']['Statement']
        writes = [statement for statement in statements if 'dynamodb:PutItem' in statement['Action']]
        self.assertEqual(len(writes), 1)
        self.assertEqual(writes[0]['Condition']['ForAnyValue:StringEquals']['dynamodb:EnclosingOperation'],
                         ['TransactWriteItems'])
        self.assertEqual(writes[0]['Resource'], {'Ref': 'JournalTableArn'})

    def test_runtime_role_pins_all_journal_access_to_unqualified_function_arn(self):
        role = load('journal-runtime-disabled.json')['Resources']['RuntimeRole']['Properties']
        statements = role['Policies'][0]['PolicyDocument']['Statement']
        expected = {'Fn::Sub': 'arn:${AWS::Partition}:lambda:${AWS::Region}:${AWS::AccountId}:function:${FunctionName}'}
        journal_allows = [s for s in statements if s['Effect'] == 'Allow'
                          and s.get('Resource') == {'Ref': 'JournalTableArn'}]
        actions = {action for statement in journal_allows for action in statement['Action']}
        self.assertEqual(actions, {'dynamodb:DescribeTable', 'dynamodb:GetItem', 'dynamodb:Query',
                                   'dynamodb:PutItem', 'dynamodb:UpdateItem'})
        for statement in journal_allows:
            self.assertEqual(statement['Condition']['ArnEquals']['lambda:SourceFunctionArn'], expected)
        denied = next(s for s in statements if s.get('Sid') == 'DenyJournalAccessOutsidePinnedFunction')
        self.assertEqual((denied['Effect'], denied['Action'], denied['Resource']),
                         ('Deny', 'dynamodb:*', {'Ref': 'JournalTableArn'}))
        self.assertEqual(denied['Condition']['ArnNotEqualsIfExists']['lambda:SourceFunctionArn'], expected)

    def test_policy_templates_separate_action_and_recovery_and_deny_direct_invoke(self):
        api = load('journal-runtime-disabled.json')['Resources']['Api']['Properties']['Policy']['Statement']
        intents = next(statement for statement in api if statement['Sid'] == 'DenyNonActionReservation')
        self.assertEqual(intents['Effect'], 'Deny')
        self.assertEqual(intents['Condition']['ArnNotEquals']['aws:PrincipalArn'], {'Ref': 'ActionRoleArn'})
        recovery = next(statement for statement in api if statement['Sid'] == 'AllowRecoveryReadsOnly')
        self.assertTrue(all('/GET/' in resource for resource in recovery['Resource']))
        policy = load('lambda-invocation-policy.template.json')['Statement']
        direct = next(statement for statement in policy if statement['Sid'] == 'DenyDirectIamInvocations')
        self.assertEqual(direct['Effect'], 'Deny')
        self.assertEqual(direct['Condition']['BoolIfExists']['aws:PrincipalIsAWSService'], 'false')
        allow = next(statement for statement in policy if statement['Sid'] == 'AllowOnlyFixtureApiRoutes')
        self.assertNotIn('/recoveries', str(allow))
        self.assertNotIn('release', str(policy).lower())


if __name__ == '__main__':
    unittest.main()
