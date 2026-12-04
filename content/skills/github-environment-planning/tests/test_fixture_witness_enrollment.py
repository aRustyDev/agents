import base64
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release-protection'))
import experimental_repository_reservation as reservation
import fixture_dynamo_witness as provider
import fixture_witness_enrollment as enrollment
import fixture_witnessed_journal as witness


class EnrollmentTests(unittest.TestCase):
    def setUp(self):
        self.args = {'origin': 'https://api.github.com', 'repository_id': 101, 'incarnation': 'b' * 64,
            'journal_arn': 'arn:aws:dynamodb:us-east-1:111111111111:table/journal',
            'journal_table_id': '01234567-89ab-cdef-0123-456789abcdef',
            'witness_arn': 'arn:aws:dynamodb:us-east-1:222222222222:table/witness',
            'witness_table_id': 'abcdef01-2345-6789-abcd-ef0123456789',
            'initializer_role_arn': 'arn:aws:iam::222222222222:role/fixture-init',
            'journal_runtime_role_arn': 'arn:aws:iam::111111111111:role/fixture-runtime',
            'journal_readback_role_arn': 'arn:aws:iam::111111111111:role/fixture-readback'}

    def test_exact_genesis_row_and_scoped_requests(self):
        plan = enrollment.make_plan(**self.args)
        genesis = reservation.genesis_entry(self.args['origin'], self.args['repository_id'], self.args['incarnation'])
        self.assertEqual(base64.b64decode(plan['journal_genesis_expected']['data']['B']), genesis)
        self.assertEqual(plan['journal_identity']['history_digest'], witness.history_digest((genesis,)))
        self.assertEqual(plan['put_item']['Item'], plan['readback_expected'])
        self.assertTrue(plan['readback']['ConsistentRead'])
        self.assertTrue(plan['journal_head_read']['ConsistentRead'])
        self.assertIn('attribute_not_exists', plan['put_item']['ConditionExpression'])
        state = plan['readback_expected']['state']['S']
        pins = witness.Pins(reservation.domain_for_origin(self.args['origin']) + ':101', self.args['incarnation'],
            self.args['journal_arn'] + '#' + self.args['journal_table_id'],
            self.args['witness_arn'] + '#' + self.args['witness_table_id'])
        self.assertEqual(provider._decode(state, pins).phase, 'sealed')
        statements = plan['initializer_identity_policy']['Statement']
        self.assertTrue(all(x['Resource'] == self.args['witness_arn'] for x in statements))
        self.assertEqual(statements[1]['Condition']['ForAllValues:StringEquals']['dynamodb:LeadingKeys'],
                         [plan['readback']['Key']['pk']['S']])
        self.assertEqual(statements[1]['Condition']['Null'], {'dynamodb:LeadingKeys': 'false'})
        reader = plan['journal_readback_identity_policy']['Statement'][1]
        self.assertEqual(reader['Action'], ['dynamodb:GetItem', 'dynamodb:Query'])
        self.assertEqual(reader['Condition']['Null'], {'dynamodb:LeadingKeys': 'false'})
        temporary = plan['journal_resource_policy_temporary']['Statement']
        self.assertIn(self.args['journal_readback_role_arn'], temporary[0]['Condition']['ArnNotEquals']['aws:PrincipalArn'])
        self.assertEqual(temporary[2]['NotAction'], ['dynamodb:GetItem', 'dynamodb:Query', 'dynamodb:DescribeTable'])
        self.assertEqual(temporary[3]['Condition']['ForAnyValue:StringNotEquals']['dynamodb:LeadingKeys'],
                         [plan['journal_head_read']['Key']['pk']['S']])
        self.assertEqual(temporary[4]['Condition']['Null'], {'dynamodb:LeadingKeys': 'true'})
        self.assertEqual(plan, enrollment.make_plan(**self.args))

    def test_invalid_account_role_and_genesis_pins_fail(self):
        changes = ({'witness_arn': self.args['witness_arn'].replace('222222222222', '111111111111')},
                   {'initializer_role_arn': 'arn:aws:iam::111111111111:role/fixture-init'},
                   {'journal_readback_role_arn': self.args['journal_runtime_role_arn']},
                   {'journal_table_id': 'wrong'}, {'witness_table_id': 'wrong'},
                   {'journal_table_id': '-' * 36},
                   {'origin': 'http://api.github.com'}, {'repository_id': True}, {'incarnation': 'b' * 63})
        for change in changes:
            with self.subTest(change=change), self.assertRaises(enrollment.EnrollmentError):
                enrollment.make_plan(**dict(self.args, **change))


if __name__ == '__main__':
    unittest.main()
