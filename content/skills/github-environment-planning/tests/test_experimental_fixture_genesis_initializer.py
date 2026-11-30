import json
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

ASSETS = Path(__file__).resolve().parents[1] / 'assets/release-protection'
sys.path.insert(0, str(ASSETS))
import experimental_fixture_genesis_initializer as initializer
import experimental_fixed_genesis_service as genesis
import test_experimental_dynamodb_journal as fixture
from test_experimental_fixed_genesis_service import AtomicReadClient


class GenesisClient(AtomicReadClient):
    """In-memory fixture only; does not emulate AWS permissions or durability."""
    def __init__(self):
        super().__init__()
        self.requests = []
        self.write_response = {'ResponseMetadata': {'HTTPStatusCode': 200, 'RetryAttempts': 0}}
        self.fail = None

    def transact_write_items(self, **kwargs):
        self.requests.append(kwargs)
        if self.fail == 'before':
            raise OSError('private before')
        puts = [part['Put'] for part in kwargs['TransactItems']]
        if self.entries:
            raise RuntimeError('conditional check failed')
        self.partition = puts[0]['Item']['pk']['S']
        self.revision = int(puts[0]['Item']['revision']['N'])
        self.entries = [puts[1]['Item']['data']['B']]
        if self.fail == 'after':
            raise OSError('private after')
        return self.write_response


def sync_context():
    return SimpleNamespace(client_context=SimpleNamespace(
        custom={'purpose': 'issue-868-fixture-synchronous-v1'}))


class InitializerTests(unittest.TestCase):
    def setUp(self):
        self.client = GenesisClient()
        self.env = {'FIXTURE_TABLE_ARN': fixture.ARN, 'FIXTURE_TABLE_ID': fixture.TABLE_ID,
                    'AWS_REGION': 'us-east-1', 'FIXTURE_INITIALIZATION_ENABLED': 'true'}

    def run_handler(self, event=None):
        with patch.dict(os.environ, self.env, clear=True), patch.object(initializer.dynamo, 'make_client', return_value=self.client):
            return initializer.handler({} if event is None else event, sync_context())

    def test_fixed_synthetic_transaction_and_full_confirmation(self):
        self.assertEqual(self.run_handler(), {'result': 'synthetic-genesis-observed'})
        expected = genesis.FixedGenesisService(genesis.GenesisPins(
            fixture.ARN, fixture.TABLE_ID, 'us-east-1', 'b' * 64, 'a' * 64, 1, 'c' * 64), None)
        self.assertEqual(self.client.requests, [expected.request_for_review()])
        first, second = [part['Put'] for part in self.client.requests[0]['TransactItems']]
        self.assertEqual([first['Item']['sk']['S'], second['Item']['sk']['S']],
                         ['head', 'entry#00000000000000000000'])
        self.assertTrue(all(p['TableName'] == fixture.ARN for p in (first, second)))
        self.assertTrue(all(p['ConditionExpression'] == 'attribute_not_exists(#pk) AND attribute_not_exists(#sk)'
                            for p in (first, second)))
        self.assertEqual(len(self.client.atomic_reads), 1)
        self.assertGreater(self.client.query_count, 0)
        with self.assertRaises(RuntimeError):
            self.run_handler()
        self.assertEqual(len(self.client.requests), 2)

    def test_caller_payload_rejected_before_creating_client(self):
        with patch.object(initializer.dynamo, 'make_client') as make:
            for event in (None, [], {'table': fixture.ARN}, {'request': {}}, ''):
                with self.subTest(event=event), self.assertRaises(RuntimeError):
                    initializer.handler(event, sync_context())
            make.assert_not_called()

    def test_missing_or_spoofed_client_context_rejected_before_creating_client(self):
        contexts = (None, SimpleNamespace(client_context=None),
                    SimpleNamespace(client_context=SimpleNamespace(custom=None)),
                    SimpleNamespace(client_context=SimpleNamespace(custom={})),
                    SimpleNamespace(client_context=SimpleNamespace(custom={
                        'purpose': 'issue-868-fixture-synchronous-v1', 'extra': 'value'})))
        with patch.dict(os.environ, self.env, clear=True), patch.object(initializer.dynamo, 'make_client') as make:
            for context in contexts:
                with self.subTest(context=context), self.assertRaises(RuntimeError):
                    initializer.handler({}, context)
            # A marker in the event cannot substitute for the runtime context.
            with self.assertRaises(RuntimeError):
                initializer.handler({'client_context': {'custom': {
                    'purpose': 'issue-868-fixture-synchronous-v1'}}}, None)
            make.assert_not_called()

    def test_bad_table_identity_stops_before_write(self):
        self.client.table_id = '00000000-0000-0000-0000-000000000002'
        with self.assertRaises(RuntimeError):
            self.run_handler()
        self.assertEqual(self.client.requests, [])

    def test_missing_or_unapproved_enable_flag_denies_before_client(self):
        for flag in (None, 'false', 'TRUE', '1', ''):
            with self.subTest(flag=flag), patch.object(initializer.dynamo, 'make_client') as make:
                env = dict(self.env)
                if flag is None:
                    del env['FIXTURE_INITIALIZATION_ENABLED']
                else:
                    env['FIXTURE_INITIALIZATION_ENABLED'] = flag
                with patch.dict(os.environ, env, clear=True), self.assertRaises(RuntimeError):
                    initializer.handler({}, sync_context())
                make.assert_not_called()

    def test_ambiguous_outcomes_do_not_retry_or_disclose_error(self):
        for failure in ('before', 'after'):
            with self.subTest(failure=failure):
                self.setUp()
                self.client.fail = failure
                with self.assertRaises(RuntimeError) as caught:
                    self.run_handler()
                self.assertNotIn('private', str(caught.exception))
                self.assertEqual(len(self.client.requests), 1)
                self.assertEqual(len(self.client.atomic_reads), 0)

    def test_bad_metadata_or_unconfirmed_pair_blocks(self):
        for outcome in ('missing', 'retry', 'noninteger', 'pair', 'advanced'):
            with self.subTest(outcome=outcome):
                self.setUp()
                if outcome == 'missing': self.client.write_response = {}
                elif outcome == 'retry': self.client.write_response['ResponseMetadata']['RetryAttempts'] = 1
                elif outcome == 'noninteger': self.client.write_response['ResponseMetadata']['HTTPStatusCode'] = True
                elif outcome == 'pair': self.client.response_override = {}
                else: self.client.after_atomic_read = lambda c: c.entries.append(b'bad')
                with self.assertRaises(RuntimeError):
                    self.run_handler()
                self.assertEqual(len(self.client.requests), 1)

    def test_template_starts_disabled_and_uses_dedicated_source_pinned_role(self):
        template = json.loads((ASSETS / 'infrastructure/fixed-genesis-fixture.json').read_text())
        self.assertEqual(template['Parameters']['EnableFixture']['Default'], 'false')
        resources = template['Resources']
        function = resources['FixtureFunction']['Properties']
        self.assertEqual(function['Handler'], 'experimental_fixture_genesis_initializer.handler')
        self.assertEqual(function['ReservedConcurrentExecutions']['Fn::If'][2], 0)
        self.assertEqual(function['Environment']['Variables']['FIXTURE_INITIALIZATION_ENABLED'],
                         {'Fn::If': ['Enabled', 'true', 'false']})
        self.assertNotIn('AWS::ApiGateway::RestApi', [item['Type'] for item in resources.values()])
        statements = resources['FixtureRole']['Properties']['Policies'][0]['PolicyDocument']['Statement']
        transactional = next(x for x in statements if x.get('Sid') == 'AllowPinnedFunctionTransactionalPut')
        self.assertEqual(transactional['Action'], 'dynamodb:PutItem')
        self.assertIn('lambda:SourceFunctionArn', transactional['Condition']['ArnEquals'])
        self.assertEqual(transactional['Condition']['ForAnyValue:StringEquals']['dynamodb:EnclosingOperation'], ['TransactWriteItems'])
        policy = resources['FixtureTable']['Properties']['ResourcePolicy']['PolicyDocument']['Statement']
        self.assertEqual({x['Sid'] for x in policy}, {'DenyNonFixtureDataAccess', 'DenyBulkForAll'})

    def test_package_is_deterministic_source_only_and_does_not_overwrite(self):
        path = ASSETS / 'infrastructure'
        sys.path.insert(0, str(path))
        try:
            spec = importlib.util.spec_from_file_location('genesis_builder', path / 'build_genesis_fixture_package.py')
            builder = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(builder)
            with tempfile.TemporaryDirectory() as temp:
                first, second = Path(temp) / 'first.zip', Path(temp) / 'second.zip'
                self.assertEqual(builder.build(first), builder.build(second))
                self.assertEqual(first.read_bytes(), second.read_bytes())
                with zipfile.ZipFile(first) as archive:
                    self.assertEqual(tuple(archive.namelist()), builder.GENESIS_SOURCES)
                with self.assertRaises(FileExistsError):
                    builder.build(first)
        finally:
            sys.path.remove(str(path))


if __name__ == '__main__':
    unittest.main()
