import copy
import hashlib
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
ASSETS = Path(__file__).resolve().parents[1] / 'assets'
sys.path.insert(0, str(ASSETS / 'release'))
import preview


class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.repo = root / 'repo'
        self.templates = root / 'assets'
        self.repo.mkdir()
        self.templates.mkdir()
        self.selection = {'selected': ['release/proposal', 'release/git-cliff', 'release/changelog'],
                          'owner': 'release owner', 'origin': 'reviewed maintainer selection'}

    def run_preview(self, mode='standalone', selection=None):
        return preview._preview(str(self.repo), selection or self.selection, mode, str(self.templates))

    def write(self, root, path, contents):
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(contents)
        return target

    def snapshot(self, root):
        return {str(p.relative_to(root)): (p.read_bytes() if p.is_file() and not p.is_symlink() else None)
                for p in root.rglob('*')}

    def test_missing_templates_are_blocked_and_do_not_change_repo(self):
        self.write(self.repo, 'CHANGELOG.md', b'# Changelog\n\nHandwritten history\n')
        before = self.snapshot(self.repo)
        first = self.run_preview()
        self.assertEqual(first, self.run_preview('guided'))
        self.assertEqual(first, self.run_preview())
        self.assertEqual(first['changes'], [])
        self.assertEqual([x['status'] for x in first['contributions']], ['blocked'] * 3)
        self.assertEqual(before, self.snapshot(self.repo))
        self.assertEqual(first['contributions'][0]['reason'],
                         'A reviewed section-aware changelog adapter is unavailable')
        self.assertIsNone(first['contributions'][1]['proposed'])

    def test_created_file_then_identical_reuse_yields_empty_second_diff(self):
        source = self.write(self.templates, 'workflows/release-proposal.yml', b'name: proposal\n')
        selected = {'selected': ['release/proposal'], 'owner': 'owner', 'origin': 'fixture'}
        before = self.snapshot(self.repo)
        first = self.run_preview(selection=selected)
        self.assertEqual(first['contributions'][0]['status'], 'create')
        self.assertEqual(first['changes'], ['.github/workflows/release-proposal.yml'])
        self.assertEqual(before, self.snapshot(self.repo))
        # The test applies a reviewed file itself; preview never writes it.
        destination = self.write(self.repo, '.github/workflows/release-proposal.yml', source.read_bytes())
        second = self.run_preview(selection=selected)
        self.assertEqual(second['contributions'][0]['status'], 'reuse')
        self.assertEqual(second['changes'], [])
        self.assertEqual(second, self.run_preview('guided', selected))
        self.assertEqual(destination.read_bytes(), source.read_bytes())

    def test_conflicting_existing_content_is_preserved_and_blocked(self):
        self.write(self.templates, 'workflows/release-proposal.yml', b'name: expected\n')
        existing = self.write(self.repo, '.github/workflows/release-proposal.yml', b'name: hand-written\n')
        selected = {'selected': ['release/proposal'], 'owner': 'owner', 'origin': 'fixture'}
        result = self.run_preview(selection=selected)
        record = result['contributions'][0]
        self.assertEqual(record['status'], 'blocked')
        self.assertEqual(record['current']['sha256'], hashlib.sha256(existing.read_bytes()).hexdigest())
        self.assertEqual(result['changes'], [])
        self.assertEqual(existing.read_bytes(), b'name: hand-written\n')

    def test_empty_template_never_proposes_a_create(self):
        self.write(self.templates, 'workflows/release-proposal.yml', b'')
        selected = {'selected': ['release/proposal'], 'owner': 'owner', 'origin': 'fixture'}
        result = self.run_preview(selection=selected)
        self.assertEqual(result['contributions'][0]['status'], 'blocked')
        self.assertEqual(result['changes'], [])

    def test_explicit_equivalent_destination_and_verification_are_respected(self):
        template = b'name: release\n'
        self.write(self.templates, 'workflows/release-proposal.yml', template)
        self.write(self.repo, '.github/workflows/existing-release.yml', template)
        selected = {'selected': ['release/proposal'], 'owner': 'owner', 'origin': 'maintainer',
                    'destinations': {'release/proposal': '.github/workflows/existing-release.yml'}}
        result = self.run_preview(selection=selected)['contributions'][0]
        self.assertEqual(result['status'], 'reuse')
        self.assertEqual(result['destination'], '.github/workflows/existing-release.yml')
        self.assertEqual(result['verification']['argv'], ['actionlint', result['destination']])

    def test_parent_traversal_reserved_names_and_conflicting_paths_rejected(self):
        selected = {'selected': ['release/proposal'], 'owner': 'owner', 'origin': 'fixture'}
        for path in ('../outside', '/tmp/outside', '.git/config', 'x/../outside', 'x\\outside', 'x//y',
                     'file\nname', 'x' * 513):
            case = copy.deepcopy(selected)
            case['destinations'] = {'release/proposal': path}
            with self.subTest(path=path), self.assertRaises(preview.PreviewError):
                self.run_preview(selection=case)
        case = copy.deepcopy(selected)
        case['selected'].append('release/stable')
        case['destinations'] = {'release/proposal': 'same', 'release/stable': 'same'}
        with self.assertRaises(preview.PreviewError):
            self.run_preview(selection=case)

    def test_symlinks_inside_checkout_or_template_root_are_not_followed(self):
        outside = self.write(Path(self.tmp.name), 'outside.txt', b'outside')
        (self.repo / 'link').symlink_to(outside)
        self.write(self.templates, 'workflows/release-proposal.yml', b'template')
        selected = {'selected': ['release/proposal'], 'owner': 'owner', 'origin': 'fixture',
                    'destinations': {'release/proposal': 'link'}}
        self.assertEqual(self.run_preview(selection=selected)['contributions'][0]['status'], 'blocked')
        self.assertEqual(outside.read_bytes(), b'outside')
        source = self.templates / 'workflows/release-proposal.yml'
        source.unlink()
        source.symlink_to(outside)
        selected.pop('destinations')
        self.assertEqual(self.run_preview(selection=selected)['contributions'][0]['status'], 'blocked')

    def test_symlinked_parent_and_unbounded_file_block(self):
        outside = Path(self.tmp.name) / 'outside-dir'
        outside.mkdir()
        (self.repo / '.github').symlink_to(outside, target_is_directory=True)
        self.write(self.templates, 'workflows/release-proposal.yml', b'template')
        selected = {'selected': ['release/proposal'], 'owner': 'owner', 'origin': 'fixture'}
        self.assertEqual(self.run_preview(selection=selected)['contributions'][0]['status'], 'blocked')
        (self.repo / '.github').unlink()
        self.write(self.repo, '.github/workflows/release-proposal.yml', b'x' * (preview.MAX_FILE + 1))
        self.assertEqual(self.run_preview(selection=selected)['contributions'][0]['status'], 'blocked')
        self.assertEqual(list(outside.iterdir()), [])

    def test_invalid_selections_and_nonabsolute_roots_fail_closed(self):
        for invalid in ({'selected': [], 'owner': 'owner', 'origin': 'x'},
                        {'selected': ['unknown'], 'owner': 'owner', 'origin': 'x'},
                        {'selected': ['release/stable'] * 2, 'owner': 'owner', 'origin': 'x'},
                        {'selected': ['release/stable'], 'owner': '', 'origin': 'x'},
                        {'selected': ['release/stable'], 'owner': 'owner', 'origin': 'x', 'extra': 1}):
            with self.subTest(invalid=invalid), self.assertRaises(preview.PreviewError):
                self.run_preview(selection=invalid)
        with self.assertRaises(preview.PreviewError):
            preview._preview('relative', self.selection, 'standalone', str(self.templates))
        with self.assertRaises(preview.PreviewError):
            preview._preview(str(self.repo), self.selection, 'other', str(self.templates))


if __name__ == '__main__':
    unittest.main()
