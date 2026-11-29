import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / 'assets/release-protection'))
import app_host


class CompletedQuarantineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = str(Path(self.temp.name) / 'queue.sqlite')
        self.store = app_host.Store(self.path)

    def enqueue(self, store, delivery, run):
        return store.enqueue(delivery, delivery.encode(), 'sig', 'event', 101, run)

    def test_success_tombstone_blocks_distinct_delivery_after_restart(self):
        self.assertTrue(self.enqueue(self.store, 'first', 42))
        self.assertTrue(self.enqueue(self.store, 'stale', 42))
        self.assertEqual(self.store.claim()[0], 'first')
        self.store.finish('first', 'completed')
        restarted = app_host.Store(self.path)
        self.assertTrue(self.enqueue(restarted, 'unrelated', 43))
        self.assertEqual(restarted.claim()[0], 'unrelated')
        self.assertIsNone(restarted.claim())

    def test_reconciliation_never_reopens_same_run(self):
        self.assertTrue(self.enqueue(self.store, 'uncertain', 42))
        self.assertEqual(self.store.claim()[0], 'uncertain')
        self.store.finish('uncertain', 'needs_reconciliation')
        self.store.reconcile('uncertain')
        self.assertTrue(self.enqueue(self.store, 'after-reconcile', 42))
        self.assertIsNone(app_host.Store(self.path).claim())

    def test_legacy_unknown_target_tombstones_block_all_runs(self):
        for status in ('completed', 'reconciled'):
            with self.subTest(status=status):
                path = str(Path(self.temp.name) / f'legacy-{status}.sqlite')
                with sqlite3.connect(path) as db:
                    db.execute('CREATE TABLE deliveries (delivery TEXT PRIMARY KEY, digest TEXT UNIQUE NOT NULL, '
                               'body BLOB NOT NULL, signature TEXT NOT NULL, event TEXT NOT NULL, status TEXT NOT NULL)')
                    db.execute("INSERT INTO deliveries VALUES ('old', 'digest', X'00', 'sig', 'event', ?)", (status,))
                Path(path).chmod(0o600)
                old = app_host.Store(path)
                self.assertTrue(self.enqueue(old, 'fresh', 42))
                self.assertIsNone(old.claim())



if __name__ == '__main__':
    unittest.main()
