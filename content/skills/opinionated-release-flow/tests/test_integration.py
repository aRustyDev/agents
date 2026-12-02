"""Offline integration only: synthetic GitHub/OIDC/target and fake authorities."""
import base64
import contextlib
import copy
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[2]
RELEASE = ROOT / 'opinionated-release-flow'
sys.path[:0] = [str(RELEASE / 'assets/release'), str(RELEASE / 'tests'),
                str(ROOT / 'github-environment-planning/assets/release-protection')]
import receipt
import receipt_from_authorization as builder
import job_witness as witness
import oidc_validator
import stage_receipt_verifier
import operation_stage_adapter
import release_pair
import github_publisher as publisher
import lambda_target
from test_job_witness import FakeDurableStore, b64, compact
from test_github_publisher import FakeGitHub, FakeWitness

STAGE = ROOT / 'github-workflow-planning/assets/stage/.github/scripts/repo-init-stage.py'
H, S = 'a' * 40, 'f' * 40
ARN = 'arn:aws:lambda:us-east-1:123456789012:function:fixture'
TARGET = ARN + ':stage'
NOTES = 'Reviewed synthetic notes\n'
NOTES_DIGEST = 'sha256:' + hashlib.sha256(NOTES.encode()).hexdigest()
STABLE_ASSETS = {'stable.tar': b'synthetic stable asset'}


class FakeLambda:
    def __init__(self, version, digest, extra_config=None):
        self.version, self.digest = version, digest
        self.extra_config = extra_config or {}

    def get_alias(self, **kwargs):
        assert kwargs == {'FunctionName': ARN, 'Name': 'stage'}
        return {'AliasArn': TARGET, 'Name': 'stage', 'FunctionVersion': self.version,
                'RevisionId': 'fixture-revision-' + self.version,
                'RoutingConfig': {'AdditionalVersionWeights': {}}}

    def get_function_configuration(self, **kwargs):
        assert kwargs == {'FunctionName': ARN, 'Qualifier': self.version}
        config = {'FunctionArn': ARN + ':' + self.version, 'Version': self.version,
                'CodeSha256': base64.b64encode(bytes.fromhex(self.digest)).decode(),
                'PackageType': 'Zip', 'State': 'Active', 'LastUpdateStatus': 'Successful',
                'RevisionId': 'fixture-config-' + self.version, 'Runtime': 'python3.12',
                'Handler': 'index.handler', 'Role': 'arn:aws:iam::123456789012:role/fixture-runtime',
                'Layers': [], 'Environment': {'Variables': {}},
                'VpcConfig': {'SubnetIds': [], 'SecurityGroupIds': []}}
        config.update(self.extra_config)
        return config


class IntegratedFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix='issue872-offline-')
        cls.root = Path(cls.tmp.name)
        cls.openssl = '/opt/homebrew/bin/openssl' if Path('/opt/homebrew/bin/openssl').exists() else shutil.which('openssl')
        if not cls.openssl:
            raise RuntimeError('OpenSSL is required for the integration test')
        cls.private, cls.public = str(cls.root / 'signer.pem'), str(cls.root / 'signer.pub')
        cls.issuer = str(cls.root / 'issuer.pem')
        for command in ([cls.openssl, 'genpkey', '-algorithm', 'ED25519', '-out', cls.private],
                        [cls.openssl, 'pkey', '-in', cls.private, '-pubout', '-out', cls.public],
                        [cls.openssl, 'genpkey', '-algorithm', 'RSA', '-pkeyopt', 'rsa_keygen_bits:2048', '-out', cls.issuer]):
            subprocess.run(command, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        cls.key_sha256 = hashlib.sha256(subprocess.check_output([cls.openssl, 'pkey', '-pubin', '-in', cls.public, '-outform', 'DER'])).hexdigest()
        modulus = subprocess.check_output([cls.openssl, 'rsa', '-in', cls.issuer, '-noout', '-modulus'],
                                          stderr=subprocess.DEVNULL).decode().strip().split('=', 1)[1]
        cls.jwks = compact({'keys': [{'kid': 'fixture', 'kty': 'RSA', 'alg': 'RS256', 'use': 'sig',
                                      'n': b64(bytes.fromhex(modulus)), 'e': b64(b'\x01\x00\x01')}]})

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.api = FakeGitHub()
        self.tag_witness, self.release_witness = FakeWitness(), FakeWitness()
        self.pin = {}
        self.proofs = {}
        self.exclusive = True
        self.fixture_enabled = True
        self.now = 100
        self.signer = witness.OpenSSLEd25519Signer(self.private, self.public, key_sha256=self.key_sha256, openssl=self.openssl)
        self.candidate = self.make_receipt('candidate')
        self.squash = self.make_receipt('squash')
        self.policy = release_pair.PairPolicy(
            repository_id=100, pull_request=23, base_ref='refs/heads/main',
            head_ref='refs/heads/release/v1.2.3', final_head_sha=H, squash_sha=S,
            release_version='v1.2.3', candidate_stage_workflow='.github/workflows/stage.yml',
            candidate_stage_workflow_id=21, squash_stage_workflow='.github/workflows/stage.yml',
            squash_stage_workflow_id=21, candidate_producer_workflow='.github/workflows/candidate.yml',
            candidate_producer_workflow_id=11, squash_producer_workflow='.github/workflows/stable.yml',
            squash_producer_workflow_id=12, target=TARGET, release_packages=('@scope/pkg',),
            release_notes_digest=NOTES_DIGEST)

    def make_receipt(self, mode, extra_config=None):
        candidate = mode == 'candidate'
        source, stage_run, job_id, check_id = (H, 101, 102, 103) if candidate else (S, 201, 202, 203)
        version = '1' if candidate else '2'
        bundle = b'candidate bundle' if candidate else b'squash bundle'
        digest = hashlib.sha256(bundle).hexdigest()
        assets = {'candidate.tar': b'candidate asset'} if candidate else STABLE_ASSETS
        inventory = [{'name': k, 'size': len(v), 'sha256': hashlib.sha256(v).hexdigest()}
                     for k, v in sorted(assets.items())]
        record = {'authorized': True, 'identity_schema': 'repo-init-stage/v2', 'mode': mode,
                  'repository_id': '100', 'base_repository_id': '100', 'head_repository_id': '100',
                  'pull_request': '23', 'base_ref': 'refs/heads/main',
                  'head_ref': 'refs/heads/release/v1.2.3', 'final_head_sha': H, 'source_sha': source,
                  'release_version': 'v1.2.3', 'producer_workflow': '.github/workflows/candidate.yml' if candidate else '.github/workflows/stable.yml',
                  'producer_workflow_id': '11' if candidate else '12', 'producer_job_id': '301' if candidate else '401',
                  'producer_check_run_id': '302' if candidate else '402', 'producer_run_id': '303' if candidate else '403',
                  'producer_attempt': '1', 'producer_run_sha': 'b' * 40, 'producer_workflow_sha': 'c' * 40,
                  'artifact_id': '304' if candidate else '404', 'archive_sha256': 'd' * 64,
                  'bundle_sha256': digest, 'attestation_digest': 'sha256:' + 'e' * 64,
                  'target': TARGET, 'release_notes_digest': NOTES_DIGEST, 'bundle_path': 'bundle.zip',
                  'release_packages': ['@scope/pkg'], 'asset_inventory': inventory,
                  'inventory_digest': receipt.inventory_digest(inventory)}
        if not candidate:
            record.update(triggering_push_run_id='777', triggering_push_attempt='1',
                          triggering_push_before_sha='8' * 40, triggering_push_sha='9' * 40)
        raw_input = self.root / (mode + '-adapter.json')
        output = self.root / (mode + '-stage-final.json')
        adapter = self.root / (mode + '-adapter')
        request = self.root / (mode + '-request')
        request.write_text('fixture')
        raw_input.write_text(json.dumps(record))
        adapter.write_text('#!/bin/sh\ncat ' + repr(str(raw_input)) + '\n')
        adapter.chmod(0o700)
        subprocess.run([sys.executable, str(STAGE), 'authorize', '--adapter', str(adapter), '--request',
                        str(request), '--repository-id', '100', '--output', str(output)], check=True)
        auth = output.read_bytes()
        context = builder.StageContext(100, '.github/workflows/stage.yml', 21, '2' * 40, '3' * 40,
                                       stage_run, 1, job_id, check_id)
        policy = lambda_target.TargetPolicy(ARN, 'stage', version, digest)
        approved_config = FakeLambda(version, digest).get_function_configuration(
            FunctionName=ARN, Qualifier=version)
        observed = lambda_target.observe_stage_target(
            policy, FakeLambda(version, digest, extra_config),
            lambda alias, selected: lambda_target.IntegrationResult(
                alias == TARGET and selected == version, (version, version)),
            verify_configuration=lambda selected, cfg: selected == policy
                and {key: value for key, value in cfg.items() if key != 'ResponseMetadata'} == approved_config)
        # The source association is a test-only independently supplied fixture
        # fact, not inferred from an untrusted receipt or a real provider.
        target_bytes = compact({'observation': asdict(observed), 'served_source': source})
        target = builder.TargetEvidence(TARGET, version, source, digest, target_bytes)
        target_digest = 'sha256:' + hashlib.sha256(target_bytes).hexdigest()
        suite_bytes = compact({'stage_run_id': stage_run, 'target_digest': target_digest, 'result': 'success'})
        integration = builder.IntegrationEvidence(TARGET, version, source, digest, target_digest,
                                                  'success', suite_bytes)
        built = builder.build_receipt(
            auth, context, target, integration,
            verify_authorization=lambda raw: raw == auth and json.loads(raw)['source_sha'] == source,
            verify_stage_context=lambda value: value == context and value.run_id == stage_run,
            verify_target_observation=lambda job, value: job == context and value == target
                and json.loads(value.observation_bytes)['served_source'] == source,
            verify_integration=lambda job, target_value, value: job == context and target_value == target
                and value == integration and json.loads(value.evidence_bytes)['stage_run_id'] == stage_run)
        expected = witness.ExpectedJob(
            repository='owner/repo', repository_id=100, workflow_id=21,
            workflow_ref='owner/repo/.github/workflows/stage.yml@refs/heads/main',
            workflow_sha='3' * 40, ref='refs/heads/main', sha='2' * 40,
            event_name='workflow_dispatch', run_id=stage_run, run_attempt=1,
            job_id=job_id, check_run_id=check_id, job_name='stage', environment='stage')
        metadata = {'id': stage_run, 'run_attempt': 1, 'workflow_id': 21, 'head_sha': '2' * 40,
                    'event': 'workflow_dispatch', 'head_branch': 'main', 'path': '.github/workflows/stage.yml',
                    'status': 'in_progress', 'conclusion': None,
                    'repository': {'id': 100, 'full_name': 'owner/repo'},
                    'head_repository': {'id': 100, 'full_name': 'owner/repo'}}
        job = {'id': job_id, 'run_id': stage_run, 'run_attempt': 1, 'head_sha': '2' * 40,
               'check_run_url': 'https://api.github.com/repos/owner/repo/check-runs/' + str(check_id),
               'name': 'stage', 'status': 'in_progress', 'conclusion': None}

        def observation(complete):
            run, item = copy.deepcopy(metadata), copy.deepcopy(job)
            if complete:
                run.update(status='completed', conclusion='success')
                item.update(status='completed', conclusion='success')
            listing = SimpleNamespace(complete=True, run_id=stage_run, attempt=1, total_count=1, jobs=[item])
            return witness.AttemptObservation(run, listing)

        def validator(audience):
            return oidc_validator.GitHubOIDCValidator(audience, fetch_jwks=lambda: self.jwks,
                                                     openssl=self.openssl, clock=lambda: self.now)
        store = FakeDurableStore()
        service = witness.JobWitness(expected, store, validator, lambda _: observation(False), self.signer,
                                     clock=lambda: self.now, nonce_factory=lambda _: format(stage_run, '064x'))
        receipt_digest = 'sha256:' + hashlib.sha256(built).hexdigest()
        challenge = service.challenge(receipt_digest)
        claims = {'iss': witness.ISSUER, 'aud': challenge['audience'], 'iat': 90, 'nbf': 90, 'exp': 110,
                  'repository': 'owner/repo', 'repository_id': '100', 'workflow_ref': expected.workflow_ref,
                  'workflow_sha': expected.workflow_sha, 'ref': expected.ref, 'sha': expected.sha,
                  'event_name': expected.event_name, 'run_id': str(stage_run), 'run_attempt': '1',
                  'check_run_id': str(check_id), 'environment': 'stage'}
        header = b64(compact({'alg': 'RS256', 'kid': 'fixture', 'typ': 'JWT'}))
        to_sign = (header + '.' + b64(compact(claims))).encode('ascii')
        signature = subprocess.check_output([self.openssl, 'dgst', '-sha256', '-sign', self.issuer],
                                            input=to_sign, stderr=subprocess.DEVNULL)
        token = to_sign.decode() + '.' + b64(signature)
        signed = service.sign(receipt_digest, challenge['nonce'], token)
        self.assertNotIn(token, repr(signed))
        self.pin[mode] = {'source': source, 'auth': auth, 'target_bytes': target_bytes,
                          'suite_bytes': suite_bytes, 'expected': expected, 'completed': observation(True)}
        self.proofs[mode] = signed
        return built

    def provenance(self, data):
        item = receipt.parse_receipt(data)
        fact = self.pin[item['mode']]
        return (item['source_sha'] == fact['source'] and
                item['authorization_digest'] == 'sha256:' + hashlib.sha256(fact['auth']).hexdigest() and
                item['producer_workflow_id'] == (11 if item['mode'] == 'candidate' else 12))

    def target(self, data):
        item = receipt.parse_receipt(data)
        fact = self.pin[item['mode']]
        return (item['target'] == TARGET and item['serving_revision'] == fact['source'] and
                item['target_observation_digest'] == 'sha256:' + hashlib.sha256(fact['target_bytes']).hexdigest() and
                item['integration_evidence_digest'] == 'sha256:' + hashlib.sha256(fact['suite_bytes']).hexdigest())

    def signed(self, data):
        item = receipt.parse_receipt(data)
        fact = self.pin[item['mode']]
        return stage_receipt_verifier.verify_stage_receipt(
            data, self.proofs[item['mode']], fact['expected'], self.public, key_sha256=self.key_sha256, openssl=self.openssl,
            lookup_completed_attempt=lambda expected: fact['completed'] if expected == fact['expected'] else None,
            verify_provenance=self.provenance, verify_target=self.target)

    def merged(self, policy, candidate, squash):
        c, s = receipt.parse_receipt(candidate), receipt.parse_receipt(squash)
        return (policy == self.policy and c['source_sha'] == H and s['source_sha'] == S
                and s['triggering_push_run_id'] == 777 and s['triggering_push_sha'] == '9' * 40)

    def pair(self, candidate, squash, assets):
        return release_pair.verify_pair(self.policy, candidate, squash, assets,
                                        verify_signature=self.signed, verify_provenance=self.provenance,
                                        verify_target=self.target, verify_merge=self.merged)

    @contextlib.contextmanager
    def guard(self):
        yield lambda: self.exclusive is True and self.fixture_enabled is True

    def authorize(self, effect, pair):
        return (self.fixture_enabled is True and self.exclusive is True and
                effect in {'read', 'create-tag-object', 'reserve-tag-object', 'create-tag-ref',
                           'seal-tag-object', 'create-draft', 'reserve-release-id', 'upload-asset',
                           'publish', 'verify-publication'} and pair.final_head_sha == H and pair.squash_sha == S)

    def verify_published(self, pair, rid):
        release = self.api.release(rid)
        assets = self.api.assets(rid)
        return (pair.squash_sha == S and release['immutable'] is True and release['draft'] is False
                and release['tag_name'] == 'v1.2.3' and len(assets) == 1
                and assets[0]['digest'] == 'sha256:' + hashlib.sha256(STABLE_ASSETS['stable.tar']).hexdigest())

    def publish(self, assets=None):
        return publisher.publish_stable(
            self.api, candidate_receipt=self.candidate, squash_receipt=self.squash,
            assets=STABLE_ASSETS if assets is None else assets, notes=NOTES,
            pair_verifier=self.pair, writer_guard=self.guard, authorize=self.authorize,
            verify_publication=self.verify_published, tag_witness=self.tag_witness,
            release_witness=self.release_witness,
            tagger={'name': 'Fixture', 'email': 'fixture@example.invalid', 'date': '2026-01-01T00:00:00Z'})

    def test_full_synthetic_candidate_to_squash_publication_and_retry(self):
        result = self.publish()
        self.assertEqual(result['source_sha'], S)
        self.assertEqual(self.api.writes, ['create-tag-object', 'create-tag-ref', 'create-draft',
                                           'upload-asset', 'publish'])
        self.api.writes.clear()
        self.assertEqual(self.publish(), result)
        self.assertEqual(self.api.writes, [])

    def test_publisher_pair_uses_exact_signed_stage_material(self):
        originals = {'candidate': self.candidate, 'squash': self.squash}
        pins = operation_stage_adapter.StagePins(
            'owner/repo', 100, 'refs/heads/main', '.github/workflows/stage.yml',
            21, '3' * 40, 'stage', 'stage', ('workflow_dispatch',))
        provider = operation_stage_adapter.StageEvidenceProvider(
            {'candidate': pins, 'squash': pins}, self.public, key_sha256=self.key_sha256,
            openssl=self.openssl,
            resolve_material=lambda _, identity, __, ___: operation_stage_adapter.ReceiptMaterial(
                originals[identity['kind']], self.proofs[identity['kind']]),
            resolve_expected=lambda _, identity, __, ___: self.pin[identity['kind']]['expected'],
            verify_controller=lambda _, expected, __: expected in
                (self.pin['candidate']['expected'], self.pin['squash']['expected']),
            lookup_completed_attempt=lambda _, expected: next(
                item['completed'] for item in self.pin.values() if item['expected'] == expected),
            verify_provenance=lambda _, data, __: self.provenance(data),
            verify_target=lambda _, data, __: self.target(data),
            verify_release_context=lambda _, data, __: data in originals.values())
        snapshot = {'repository_id': 100, 'ref': 'refs/heads/main'}

        def signed(data):
            mode = receipt.parse_receipt(data)['mode']
            run = self.pin[mode]['completed'].run
            return provider.verify_publisher_receipt(snapshot, data, run, self.api)

        self.signed = signed
        changed = receipt.parse_receipt(self.candidate)
        changed['target_version'] = '99'
        self.assertEqual(receipt.operation_identity(changed),
                         receipt.operation_identity(receipt.parse_receipt(self.candidate)))
        self.candidate = receipt.encode_receipt(changed)
        with self.assertRaises(publisher.PublishError):
            self.publish()
        self.assertEqual(self.api.writes, [])
        self.candidate = originals['candidate']
        self.assertEqual(self.publish()['source_sha'], S)

    def test_substituted_sibling_signature_or_asset_causes_zero_writes(self):
        original = copy.deepcopy(self.proofs['squash'])
        self.proofs['squash'] = copy.deepcopy(self.proofs['candidate'])
        with self.assertRaises(publisher.PublishError):
            self.publish()
        self.assertEqual(self.api.writes, [])
        self.proofs['squash'] = original
        self.api = FakeGitHub()
        with self.assertRaises(publisher.PublishError):
            self.publish({'stable.tar': b'substituted'})
        self.assertEqual(self.api.writes, [])
        # The same pair and controls remain valid once the asset is restored.
        self.assertEqual(self.publish()['source_sha'], S)

    def test_unreviewed_execution_configuration_cannot_issue_receipt(self):
        with self.assertRaises(lambda_target.TargetDenied):
            self.make_receipt('candidate', extra_config={
                'FileSystemConfigs': [{'Arn': 'unreviewed', 'LocalMountPath': '/mnt/extra'}]})
        self.assertEqual(self.api.writes, [])


if __name__ == '__main__':
    unittest.main()
