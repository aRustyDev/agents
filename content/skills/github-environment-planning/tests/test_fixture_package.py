import base64
import hashlib
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1] / 'assets/release-protection'
spec = importlib.util.spec_from_file_location('fixture_package_builder', ROOT / 'infrastructure/build_fixture_package.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class FixturePackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)

    def test_reproducible_package_imports_and_hard_denies(self):
        first = self.directory / 'fixture-one.zip'
        second = self.directory / 'fixture-two.zip'
        one = builder.build(first)
        two = builder.build(second)
        self.assertEqual(first.read_bytes(), second.read_bytes())
        self.assertEqual(one, two)
        digest = hashlib.sha256(first.read_bytes()).digest()
        self.assertEqual(one, (digest.hex(), base64.b64encode(digest).decode('ascii')))
        with zipfile.ZipFile(first) as archive:
            self.assertEqual(archive.namelist(), list(builder.SOURCES))
            self.assertTrue(all(item.compress_type == zipfile.ZIP_STORED for item in archive.infolist()))
        result = subprocess.run([sys.executable, '-I', '-c',
                                 "import sys;sys.path.insert(0,sys.argv[1]);"
                                 "import experimental_aws_ingress as h;"
                                 "assert h.lambda_handler({},None)['statusCode']==503", str(first)],
                                cwd=self.directory, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_existing_output_is_never_overwritten(self):
        path = self.directory / 'existing.zip'
        path.write_bytes(b'existing bytes')
        with self.assertRaises(FileExistsError):
            builder.build(path)
        self.assertEqual(path.read_bytes(), b'existing bytes')

    def test_unlisted_files_are_excluded_and_linked_sources_rejected(self):
        sources = self.directory / 'sources'
        sources.mkdir()
        for name in builder.SOURCES:
            shutil.copyfile(ROOT / name, sources / name)
        (sources / 'release-private-key.pem').write_bytes(b'not included')
        expected = builder._archive_bytes(sources)
        (sources / 'release-private-key.pem').write_bytes(b'changed')
        self.assertEqual(expected, builder._archive_bytes(sources))
        (sources / builder.SOURCES[0]).unlink()
        (sources / builder.SOURCES[0]).symlink_to(sources / builder.SOURCES[1])
        with self.assertRaises(OSError):
            builder._archive_bytes(sources)


if __name__ == '__main__':
    unittest.main()
