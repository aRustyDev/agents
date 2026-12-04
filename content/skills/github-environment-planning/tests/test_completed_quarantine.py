import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / 'assets/release-protection'))
import app_host


class CompletedQuarantineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = str(Path(self.temp.name) / 'queue.sqlite')
        self.store = app_host.Store.initialize_fresh_offline(self.path, operator_attests_new_and_reviewed=True)

    def enqueue(self, store, delivery, run):
        return store.enqueue(delivery, delivery.encode(), 'sig', 'event', 101, run)

    def test_success_tombstone_blocks_distinct_delivery_after_restart(self):
        self.assertTrue(self.enqueue(self.store, 'first', 42))
        self.assertTrue(self.enqueue(self.store, 'stale', 42))
        self.assertEqual(self.store.claim()[0], 'first')
        self.store.finish('first', 'awaiting_reconciliation')
        restarted = app_host.Store(self.path)
        self.assertTrue(self.enqueue(restarted, 'unrelated', 43))
        self.assertIsNone(restarted.claim())
        restarted.reconcile('first')
        self.assertEqual(restarted.claim()[0], 'unrelated')
        self.assertIsNone(restarted.claim())

    def test_legacy_completed_blocks_all_until_explicit_reconciliation(self):
        self.assertTrue(self.enqueue(self.store, 'old-success', 42))
        self.assertEqual(self.store.claim()[0], 'old-success')
        # Simulate a record written by the older worker, without automatic migration.
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE deliveries SET status='completed' WHERE delivery='old-success'")
        self.assertTrue(self.enqueue(self.store, 'same-run', 42))
        self.assertTrue(self.enqueue(self.store, 'other-run', 43))
        restarted = app_host.Store(self.path)
        self.assertIsNone(restarted.claim())
        restarted.reconcile('old-success')
        self.assertEqual(restarted.claim()[0], 'other-run')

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
                with self.assertRaises(app_host.HostError):
                    app_host.Store(path)
                old = app_host.Store.adopt_legacy_offline(path, operator_attests_stopped_and_drained=True)
                self.assertTrue(self.enqueue(old, 'fresh', 42))
                self.assertIsNone(old.claim())

    def test_invalid_or_null_status_blocks_any_claim_and_reconciliation(self):
        for index, status in enumerate((None, 'unknown', 'QUEUED', sqlite3.Binary(b'queued'))):
            with self.subTest(status=status):
                path = str(Path(self.temp.name) / f'bad-status-{index}.sqlite')
                with closing(sqlite3.connect(path)) as db, db:
                    db.execute('CREATE TABLE deliveries (delivery TEXT PRIMARY KEY, digest TEXT UNIQUE NOT NULL, '
                               'body BLOB NOT NULL, signature TEXT NOT NULL, event TEXT NOT NULL, '
                               'status TEXT COLLATE NOCASE, target TEXT)')
                    db.execute("INSERT INTO deliveries VALUES ('old', 'digest', X'00', 'sig', 'event', ?, '[101,42]')", (status,))
                Path(path).chmod(0o600)
                with self.assertRaises(app_host.HostError):
                    app_host.Store(path)
                with self.assertRaisesRegex(app_host.HostError, 'Unrecognized legacy queue schema'):
                    app_host.Store.adopt_legacy_offline(path, operator_attests_stopped_and_drained=True)
                with closing(sqlite3.connect(path)) as db, db:
                    self.assertEqual(db.execute("SELECT status FROM deliveries WHERE delivery='old'").fetchone(), (status,))

    def test_unknown_status_in_adopted_schema_blocks_claim_and_reconciliation(self):
        for index, status in enumerate(('unknown', 'QUEUED', sqlite3.Binary(b'queued'))):
            with self.subTest(status=status):
                path = str(Path(self.temp.name) / f'bad-adopted-status-{index}.sqlite')
                store = app_host.Store.initialize_fresh_offline(path, operator_attests_new_and_reviewed=True)
                self.assertTrue(self.enqueue(store, 'old', 42))
                self.assertTrue(self.enqueue(store, 'fresh', 43))
                with closing(sqlite3.connect(path)) as db, db:
                    db.execute("UPDATE deliveries SET status=? WHERE delivery='old'", (status,))
                with self.assertRaisesRegex(app_host.HostError, 'Delivery state is invalid'):
                    store.claim()
                with self.assertRaisesRegex(app_host.HostError, 'Delivery state is invalid'):
                    store.reconcile('old')

    def test_malformed_tombstone_target_blocks_claim_after_restart(self):
        targets = ('', '[101, 42]', '[101,42', '[true,42]', '[101,0]',
                   '[101,42,43]', '{}', sqlite3.Binary(b'[101,42]'), 'x' * 129)
        for index, target in enumerate(targets):
            with self.subTest(target=target):
                path = str(Path(self.temp.name) / f'bad-target-{index}.sqlite')
                store = app_host.Store.initialize_fresh_offline(path, operator_attests_new_and_reviewed=True)
                self.assertTrue(self.enqueue(store, 'old', 42))
                self.assertEqual(store.claim()[0], 'old')
                store.finish('old', 'awaiting_reconciliation')
                store.reconcile('old')
                self.assertTrue(self.enqueue(store, 'same-run', 42))
                self.assertTrue(self.enqueue(store, 'different-run', 43))
                with closing(sqlite3.connect(path)) as db, db:
                    db.execute("UPDATE deliveries SET target=? WHERE delivery='old'", (target,))
                restarted = app_host.Store(path)
                with self.assertRaisesRegex(app_host.HostError, 'Delivery target is invalid'):
                    restarted.claim()
                with closing(sqlite3.connect(path)) as db, db:
                    self.assertEqual(db.execute("SELECT count(*) FROM deliveries WHERE status='queued'").fetchone(), (2,))

    def test_malformed_unsettled_target_cannot_be_reconciled(self):
        self.assertTrue(self.enqueue(self.store, 'uncertain', 42))
        self.assertEqual(self.store.claim()[0], 'uncertain')
        self.store.finish('uncertain', 'needs_reconciliation')
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE deliveries SET target='[101, 42]' WHERE delivery='uncertain'")
        with self.assertRaisesRegex(app_host.HostError, 'Delivery target is invalid'):
            self.store.reconcile('uncertain')
        with closing(sqlite3.connect(self.path)) as db, db:
            self.assertEqual(db.execute("SELECT status FROM deliveries WHERE delivery='uncertain'").fetchone(),
                             ('needs_reconciliation',))

    def test_unreasonably_large_target_is_rejected_before_enqueue(self):
        with self.assertRaises(app_host.HostError):
            self.store.enqueue('large', b'large', 'sig', 'event', 101, 10**128)



if __name__ == '__main__':
    unittest.main()
