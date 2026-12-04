import io
from pathlib import Path
import subprocess
import sys
import unittest
import zipfile
from dataclasses import replace

import test_fixture_release_intake as base
import test_shared_fixture_journal as fixture
import experimental_aws_ingress as ingress
import experimental_repository_reservation as reservations
import fixture_runtime_composition as composition
import fixture_witnessed_journal as witness
import test_fixture_witnessed_journal as witness_test
import test_fixture_runtime_ingress as ingress_test

ROOT = Path(__file__).resolve().parents[1] / 'assets/release-protection'
sys.path.insert(0, str(ROOT / 'infrastructure'))
import build_runtime_package as packaging


class CompositionTests(unittest.TestCase):
    def setUp(self):
        case = base.TestFixtureIntake()
        case.setUp()
        self.case = case
        self.recovery = 'AROAABCDEFGHIJKLMNOQ'
        table = case.fixture.store
        domain = reservations.domain_for_origin(fixture.ORIGIN)
        pins = witness.Pins(f'{domain}:101', fixture.INCARNATION, f'{fixture.ARN}#{fixture.TABLE_ID}', 'separate/witness')
        genesis = case.fixture.client.entries[0]
        self.witness = witness_test.Witness(witness.WitnessState(pins, 'sealed', 1, witness.history_digest((genesis,))))
        self.config = composition.FixtureConfig(
            ingress.IngressConfig('abcdefghij', '123456789012', 'fixture', frozenset({fixture.ROLE, self.recovery})),
            fixture.REPOSITORY, case.config, case.cfg, fixture.APPS, fixture.ARN, fixture.TABLE_ID, 'us-east-1',
            fixture.INCARNATION, pins, frozenset({fixture.ROLE, self.recovery}), frozenset({fixture.ROLE}),
            frozenset({self.recovery}), frozenset({fixture.ROLE}), fixture.ROLE)
        self.deps = composition.FixtureDependencies(case.fixture.client, self.witness, lambda data: b'qualified report',
                                                    lambda app: 'fixture-app-jwt', b'fixture-webhook-secret')

    def test_composes_only_enrolled_witnessed_state(self):
        handler = composition.make_handler(self.config, self.deps)
        self.assertEqual(handler({}, None)['statusCode'], 503)
        self.assertEqual(handler(ingress_test.event('/v1/status', method='GET'), None)['statusCode'], 200)
        self.assertEqual(composition.lambda_handler({}, None)['statusCode'], 503)
        self.assertEqual(len(self.case.fixture.client.entries), 1)

    def test_missing_mismatched_or_pending_dependencies_deny(self):
        for config, deps in ((self.config, replace(self.deps, settlement_verifier=None)),
                             (self.config, replace(self.deps, witness_adapter=None)),
                             (replace(self.config, witness_pins=replace(self.config.witness_pins, incarnation='other')), self.deps),
                             (replace(self.config, recovery_roles=frozenset({fixture.ROLE})), self.deps)):
            with self.assertRaises(composition.CompositionError):
                composition.compose(config, deps)
        self.witness.state = replace(self.witness.state, phase='pending')
        with self.assertRaises(composition.CompositionError):
            composition.compose(self.config, self.deps)
        self.assertEqual(len(self.case.fixture.client.entries), 1)

    def test_package_deterministic_and_importable_with_hard_deny(self):
        data = packaging.archive(ROOT)
        self.assertEqual(data, packaging.archive(ROOT))
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            self.assertEqual(archive.namelist(), list(packaging.SOURCES))
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'runtime.zip'
            path.write_bytes(data)
            command = 'import sys; sys.path.insert(0, sys.argv[1]); import fixture_runtime_composition as c; assert c.lambda_handler({}, None)["statusCode"] == 503'
            subprocess.run([sys.executable, '-I', '-c', command, str(path)], check=True)


if __name__ == '__main__':
    unittest.main()
