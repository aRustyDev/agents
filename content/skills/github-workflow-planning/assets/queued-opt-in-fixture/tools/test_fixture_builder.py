#!/usr/bin/env python3
"""Offline behavioral checks; fake data cannot establish provenance."""
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('builder', ROOT / 'tools/build-fixture-authorization.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class FixtureBuilderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=ROOT)
        self.root = Path(self.tmp.name)
        self.result = self.root / 'result'
        self.result.mkdir()
        bundle = b'synthetic fixture bytes'
        sha = hashlib.sha256(bundle).hexdigest()
        self.record = {'repository':'fixture-owner/disposable-queue', 'repository_id':'987654321', 'producer_workflow_id':'20',
                       'producer_run_id':'21', 'producer_attempt':'1', 'source_sha':'a'*40,
                       'artifact_id':'22', 'archive_sha256':'sha256:'+'b'*64, 'bundle_sha256':sha}
        self.identity = {'scheme':'dsse-cert-sha256-v1', 'digest':'sha256:'+'c'*64}
        self.review = {'fixture_only':True, 'request_id':'queue-fixture',
            'policy':{'version':1, 'repository':'fixture-owner/disposable-queue', 'repository_id':'987654321',
              'producer_workflow':'.github/workflows/fixture-producer.yml', 'producer_workflow_id':'20',
              'signer_workflow':'fixture-owner/disposable-queue/.github/workflows/fixture-producer.yml',
              'signer_digest':'a'*40, 'predicate_type':'https://example.invalid/issue-868/optin-queue-fixture/v1',
              'bundle_path':'lambda.zip', 'producer_ref':'refs/heads/main'},
            'expected_record':copy.deepcopy(self.record), 'expected_attestation_identity':copy.deepcopy(self.identity),
            'synthetic_fields':{'pull_request':'1', 'producer_check_run_id':'23', 'head_ref':'refs/heads/fixture',
                                'release_version':'v0.0.1', 'release_packages':['fixture']}}
        (self.result / 'bundle').write_bytes(bundle)
        (self.result / 'artifact-record.json').write_text(json.dumps(self.record))
        (self.result / 'attestation-identity.json').write_text(json.dumps(self.identity))

    def tearDown(self):
        self.tmp.cleanup()

    def test_inert_adapter_matches_only_fixture_request_and_repository(self):
        out = self.root / 'review'; builder.build(self.review, self.result, out, 'fixture-owner/disposable-queue', '987654321')
        install = self.root / 'work'; (install/'.github/repo-init-stage').mkdir(parents=True)
        (install/'.github/repo-init-stage/fixture-authorization.json').write_bytes((out/'fixture-authorization.json').read_bytes())
        req = self.root/'request'; req.write_text('queue-fixture')
        env = {**os.environ,'GITHUB_REPOSITORY':'fixture-owner/disposable-queue','GITHUB_REPOSITORY_ID':'987654321'}
        ok = subprocess.run([out/'authorize', req],cwd=install,env=env,capture_output=True,text=True)
        self.assertEqual(ok.returncode,0)
        self.assertEqual(json.loads(ok.stdout)['target'],'synthetic-local-markers-only')
        self.assertNotEqual(subprocess.run([out/'authorize',req],cwd=install,env={**env,'GITHUB_REPOSITORY':'other/disposable'},capture_output=True).returncode,0)
        req.write_text('other')
        self.assertNotEqual(subprocess.run([out/'authorize',req],cwd=install,env=env,capture_output=True).returncode,0)
        req.write_text('queue-fixture')
        self.assertNotEqual(subprocess.run([out/'authorize',req],cwd=install,env={**env,'GITHUB_REPOSITORY_ID':'18'},capture_output=True).returncode,0)

    def test_repository_pins_and_shared_fixture_rejected(self):
        cases = [('fixture-owner/disposable-queue', '987654322'),
                 ('other/disposable-queue', '987654321'),
                 ('aRustyDev/issue-868-protection-fixture', '987654321'),
                 ('fixture-owner/disposable-queue', '1476240218')]
        for i, (name, repo_id) in enumerate(cases):
            with self.subTest(name=name, repo_id=repo_id):
                out = self.root / ('rejected-' + str(i))
                with self.assertRaises(ValueError):
                    builder.build(self.review, self.result, out, name, repo_id)
                self.assertFalse(out.exists())

    def test_unreviewed_or_tampered_inputs_fail_before_output(self):
        for mutate in ('record','identity','bundle','fixture_only','workflow'):
            with self.subTest(mutate=mutate):
                review = copy.deepcopy(self.review)
                if mutate == 'record': review['expected_record']['artifact_id'] = '23'
                if mutate == 'identity': review['expected_attestation_identity']['digest'] = 'sha256:'+'d'*64
                if mutate == 'bundle': review['expected_record']['bundle_sha256'] = 'e'*64
                if mutate == 'fixture_only': review['fixture_only'] = False
                if mutate == 'workflow': review['policy']['producer_workflow'] = '.github/workflows/other.yml'
                out = self.root / mutate
                with self.assertRaises((ValueError, KeyError)): builder.build(review,self.result,out,'fixture-owner/disposable-queue','987654321')
                self.assertFalse(out.exists())


if __name__ == '__main__':
    unittest.main()
