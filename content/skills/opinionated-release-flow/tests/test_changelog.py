import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
ASSETS = Path(__file__).resolve().parents[1] / 'assets'
sys.path.insert(0, str(ASSETS / 'release'))
import changelog
import preview

GIT_CLIFF = shutil.which('git-cliff')
CLI_VERSION = (subprocess.run([GIT_CLIFF, '--version'], capture_output=True, text=True).stdout.strip()
               if GIT_CLIFF else '')


@unittest.skipUnless(CLI_VERSION == 'git-cliff 2.14.2', 'Pinned Git-cliff 2.14.2 unavailable')
class RealGitCliffTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repo = Path(self.temp.name) / 'repo'
        self.repo.mkdir()
        self.git('init', '-q')
        self.git('commit', '--allow-empty', '-qm', 'baseline')
        self.base = self.git('rev-parse', 'HEAD')
        self.git('commit', '--allow-empty', '-qm',
                 'feat(api)!: ✨ add export\n\n### Added\n- Export records as CSV.\n\n'
                 'BREAKING CHANGE: response changed\n\nref: #123')
        self.head = self.git('rev-parse', 'HEAD')
        self.executable = str(Path(GIT_CLIFF).resolve())
        self.pin = hashlib.sha256(Path(self.executable).read_bytes()).hexdigest()
        self.config = (ASSETS / 'git-cliff' / 'cliff.toml').read_bytes()

    def git(self, *args):
        result = subprocess.run(['/usr/bin/git', '-C', str(self.repo), '-c', 'user.name=Fixture',
                                 '-c', 'user.email=fixture@example.invalid', '-c', 'commit.gpgsign=false',
                                 '-c', 'tag.gpgsign=false',
                                 *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
        return result.stdout.decode().strip()

    def render(self, *, head=None, config=None, pin=None):
        return changelog.render(str(self.repo), self.base, head or self.head, 'v1.2.3', '2026-12-02',
                                self.executable, pin or self.pin, self.config if config is None else config)

    def test_real_cli_preserves_manual_history_and_prior_releases(self):
        before = b'# History\n\nHandwritten introduction.\n\n'
        prior = b'## v1.2.2 - 2026-10-01\n\n### Fixed\n- Existing release note.\n'
        after = b'\nHandwritten historical material.\n'
        current = before + changelog.START + prior + changelog.END + after
        notes = self.render()['notes']
        self.assertIn(b'### Breaking changes\n- response changed (ref: #123)', notes)
        self.assertIn(b'### Added\n- Export records as CSV. (ref: #123)', notes)
        status, proposed = changelog.reconcile(current, notes)
        self.assertEqual(status, 'edit')
        self.assertEqual(proposed, before + changelog.START + notes + prior + changelog.END + after)
        self.assertEqual(changelog.reconcile(proposed, notes), ('reuse', proposed))

    def test_rc_tag_does_not_change_pinned_stable_baseline(self):
        expected = self.render()
        self.git('tag', 'v1.2.3-rc', self.head)
        self.assertEqual(self.render(), expected)
        self.assertEqual(expected['baseline'], self.base)

    def test_new_squash_notes_do_not_match_reviewed_digest(self):
        candidate = self.render()
        self.git('commit', '--allow-empty', '-qm',
                 'fix: 🐛 repair export\n\n### Fixed\n- Correct the format.\n\nref: #456')
        squash = self.render(head=self.git('rev-parse', 'HEAD'))
        self.assertNotEqual(candidate['notes_sha256'], squash['notes_sha256'])
        with self.assertRaises(changelog.ChangelogBlocked):
            changelog.verify_reviewed_notes(squash['notes'], candidate['notes_sha256'])
        self.assertTrue(changelog.verify_reviewed_notes(candidate['notes'], candidate['notes_sha256']))

    def test_preprocessor_spoof_and_wrong_executable_pin_block(self):
        config = self.config.replace(b'split_commits = false',
                  b'split_commits = false\ncommit_preprocessors = [{ pattern = "Export", replace = "Forged" }]')
        with self.assertRaises(changelog.ChangelogBlocked):
            self.render(config=config)
        with self.assertRaises(changelog.ChangelogBlocked):
            self.render(pin='0' * 64)

    def test_preview_is_read_only_and_second_preview_is_empty(self):
        changelog_path = self.repo / 'HISTORY.md'
        current = b'# Handwritten\n\n' + changelog.START + changelog.END + b'\nHistorical text.\n'
        changelog_path.write_bytes(current)
        selection = {'selected': ['release/changelog'], 'owner': 'owner', 'origin': 'fixture',
                     'destinations': {'release/changelog': 'HISTORY.md'},
                     'changelog': {'baseline': self.base, 'head': self.head, 'version': 'v1.2.3',
                                   'render_date': '2026-12-02', 'executable': self.executable,
                                   'executable_sha256': self.pin}}
        before = preview.preview(str(self.repo), selection)
        self.assertEqual(before, preview.preview(str(self.repo), selection, mode='guided'))
        self.assertEqual(changelog_path.read_bytes(), current)
        item = before['contributions'][0]
        self.assertEqual(item['status'], 'edit')
        self.assertEqual(before['changes'], ['HISTORY.md'])
        verification = subprocess.run(item['verification']['argv'], stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, check=True, text=True)
        self.assertIn('HISTORY.md', verification.stdout)
        changelog_path.write_text(item['proposed_content'])
        after = preview.preview(str(self.repo), selection)
        self.assertEqual(after['changes'], [])
        self.assertEqual(after['contributions'][0]['status'], 'reuse')


class SectionTests(unittest.TestCase):
    def test_ambiguity_and_binary_inputs_fail_closed(self):
        notes = b'## v1.2.3 - 2026-12-02\n\n### Added\n- Sample.\n'
        for content in (b'# Plain handwritten\n', changelog.START + changelog.START + changelog.END,
                        b'```\n' + changelog.START + changelog.END + b'```\n',
                        b'<!-- illustrative\n' + changelog.START + changelog.END + b'-->\n',
                        changelog.START + b'## v1.0.0 - 2026-01-01\n```\n'
                        + b'## v1.2.3 - 2026-12-02\n```\n' + changelog.END,
                        changelog.START + b'## v1.0.0 - 2026-01-01\n<!--\n'
                        + b'## v1.2.3 - 2026-12-02\nexample\n-->\n' + changelog.END,
                        changelog.START + b'garbage\n' + changelog.END,
                        changelog.START + b'\xff\n' + changelog.END,
                        changelog.START + b'\r\n' + changelog.END):
            with self.subTest(content=content), self.assertRaises(changelog.ChangelogBlocked):
                changelog.reconcile(content, notes)

    def test_untrusted_messages_are_not_silently_ignored(self):
        for message in ('unknown: message\n\n### Added\n- text\n\nref: #1',
                        'feat: x\n\n### Added\n- text\n\nref: #0',
                        'feat!: x\n\n### Added\n- text\n\nref: #1',
                        'feat: x\n\n### Added\n- <!-- repo-init:release-notes:start -->\n\nref: #1'):
            with self.subTest(message=message), self.assertRaises(changelog.ChangelogBlocked):
                changelog._extract(message)


if __name__ == '__main__':
    unittest.main()
