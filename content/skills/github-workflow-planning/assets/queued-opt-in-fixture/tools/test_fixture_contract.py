"""Local fixture contract checks; these do not establish live GitHub behavior."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT.parents[2]


class FixtureContractTest(unittest.TestCase):
    def test_prepared_files_match_sources_and_modes(self):
        import importlib.util
        import tempfile
        spec = importlib.util.spec_from_file_location('prepare', ROOT / 'tools/prepare-fixture.py')
        prepare = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(prepare)
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            (dest / '.git').mkdir()
            prepare.prepare(dest)
            files = {**prepare.PRODUCT, **{name: ROOT / name for name in prepare.FIXTURE}}
            for name, source in files.items():
                with self.subTest(name=name):
                    self.assertEqual((dest / name).read_bytes(), source.read_bytes())
                    self.assertEqual((dest / name).stat().st_mode & 0o777, source.stat().st_mode & 0o777)
            with self.assertRaises(ValueError):
                prepare.prepare(dest)

    def test_unconfigured_and_marker_only(self):
        adapters = ROOT / '.github/repo-init-stage'
        self.assertFalse((adapters / 'artifact-policy.json').exists())
        self.assertFalse((adapters / 'fixture-authorization.json').exists())
        self.assertIn('exit 1', (adapters / 'authorize').read_text())
        for name in ('deploy', 'integrate', 'verify-serving', 'record-evidence'):
            lines = (adapters / name).read_text().splitlines()
            self.assertEqual(len(lines), 3)
            self.assertTrue(lines[2].startswith('printf "ISSUE868_FIXTURE_'))

    def test_holder_matches_stage_lock(self):
        holder = (ROOT / '.github/workflows/fixture-holder.yml').read_text()
        stage = (SKILLS / 'github-workflow-planning/assets/stage/.github/workflows/repo-init-stage.yml').read_text()
        for setting in ('group: deploy-stage', 'queue: max', 'cancel-in-progress: false'):
            self.assertIn(setting, holder)
            self.assertIn(setting, stage)
        self.assertIn('sleep 600', holder)


if __name__ == '__main__':
    unittest.main()
