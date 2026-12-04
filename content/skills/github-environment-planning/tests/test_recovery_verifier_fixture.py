import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'assets' / 'release-protection'
INFRA = ROOT / 'infrastructure'
sys.path.insert(0, str(ROOT))
import experimental_history_authority as history
import experimental_blob_authority as blob


class SeedJournal:
    def __init__(self, entries):
        self.entries = tuple(x.encode('ascii') for x in entries)
    def read(self):
        return len(self.entries), self.entries


class FixtureTest(unittest.TestCase):
    def test_seed_and_newer_witness_are_valid_histories(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'seed'
            subprocess.run([sys.executable, str(INFRA / 'prepare_recovery_verifier_seed.py'),
                            '--table-arn', 'arn:aws:dynamodb:us-east-1:123456789012:table/issue-868-disposable-test',
                            '--table-id', '00000000-0000-0000-0000-000000000000', '--region', 'us-east-1',
                            '--output', str(out)], check=True)
            for entries_name, pins_name in [('history-entries.json', 'pins.json'),
                                             ('newer-entries.json', 'newer-pins.json')]:
                entries = json.loads((out / entries_name).read_text())
                pins = json.loads((out / pins_name).read_text())
                authority = history.HistoryAuthority(SeedJournal(entries), pins['domain'], repository_id=868)
                revision, records, _, head = authority._history()
                self.assertEqual((revision, head), (pins['witness_revision'], pins['witness_head']))
                self.assertEqual(records[-1].phase, 'intent')
                intent_file = 'intent.json' if revision == 2 else 'newer-intent.json'
                self.assertEqual((out / intent_file).read_bytes(), blob._encode(records[-1]))
            tx = json.loads((out / 'transaction.json').read_text())
            self.assertEqual(len(tx['TransactItems']), 3)
            self.assertTrue(all('attribute_not_exists' in item['Put']['ConditionExpression'] for item in tx['TransactItems']))

    def test_template_exposes_only_authenticated_get(self):
        template = json.loads((INFRA / 'recovery-verifier-fixture.json').read_text())
        methods = [x['Properties'] for x in template['Resources'].values() if x['Type'] == 'AWS::ApiGateway::Method']
        self.assertEqual(len(methods), 2)
        self.assertTrue(all(m['HttpMethod'] == 'GET' and m['AuthorizationType'] == 'AWS_IAM' for m in methods))
        role = template['Resources']['ReaderRole']['Properties']['Policies'][0]['PolicyDocument']['Statement'][0]
        self.assertEqual(set(role['Action']), {'dynamodb:DescribeTable', 'dynamodb:GetItem', 'dynamodb:Query'})

if __name__ == '__main__':
    unittest.main()
