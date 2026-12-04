"""Offline checks for the explicit queue adoption gate."""
from contextlib import closing
from pathlib import Path
import select
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ASSETS = Path(__file__).resolve().parents[1] / 'assets/release-protection'
sys.path.insert(0, str(ASSETS))
import app_host


class StoreAdoptionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = str(Path(self.temp.name) / 'queue.sqlite')

    def fresh(self):
        return app_host.Store.initialize_fresh_offline(self.path, operator_attests_new_and_reviewed=True)

    def legacy(self, target=True):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(app_host._LEGACY_DELIVERY_SCHEMA)
            if target:
                db.execute('ALTER TABLE deliveries ADD COLUMN target TEXT')
                db.execute(app_host._DELIVERY_INDEX)
        Path(self.path).chmod(0o600)

    def test_missing_path_never_bootstraps_and_fresh_is_explicit(self):
        with self.assertRaises(app_host.HostError): app_host.Store(self.path)
        self.assertFalse(Path(self.path).exists())
        with self.assertRaises(app_host.HostError):
            app_host.Store.initialize_fresh_offline(self.path, operator_attests_new_and_reviewed=False)
        self.fresh()
        self.assertTrue(app_host.Store(self.path).enqueue('a', b'a', 'sig', 'event', 101, 42))
        self.assertEqual(app_host.Store(self.path).claim()[0], 'a')
        with self.assertRaises(app_host.HostError): self.fresh()

    def test_existing_empty_file_is_never_silently_initialized_or_adopted(self):
        Path(self.path).touch(mode=0o600)
        with self.assertRaises(app_host.HostError): app_host.Store(self.path)
        with self.assertRaises(app_host.HostError): self.fresh()
        with self.assertRaises(app_host.HostError):
            app_host.Store.adopt_legacy_offline(self.path, operator_attests_stopped_and_drained=True)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='queue_adoption'").fetchone())
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='deliveries'").fetchone())

    def test_legacy_reconciled_and_queued_rows_require_explicit_review(self):
        self.legacy()
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executemany('INSERT INTO deliveries VALUES (?, ?, ?, ?, ?, ?, ?)', [
                ('old', 'd1', b'old', 'sig', 'event', 'reconciled', '[101,42]'),
                ('same', 'd2', b'same', 'sig', 'event', 'queued', '[101,42]'),
                ('other', 'd3', b'other', 'sig', 'event', 'queued', '[101,43]')])
            before = db.execute('SELECT * FROM deliveries ORDER BY delivery').fetchall()
        with self.assertRaises(app_host.HostError): app_host.Store(self.path)
        with self.assertRaises(app_host.HostError):
            app_host.Store.adopt_legacy_offline(self.path, operator_attests_stopped_and_drained=False)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='queue_adoption'").fetchone())
            self.assertEqual(db.execute('SELECT * FROM deliveries ORDER BY delivery').fetchall(), before)
        app_host.Store.adopt_legacy_offline(self.path, operator_attests_stopped_and_drained=True)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute('SELECT * FROM deliveries ORDER BY delivery').fetchall(), before)
        self.assertEqual(app_host.Store(self.path).claim()[0], 'other')

    def test_interrupted_adoption_rolls_back_and_preserves_legacy_row(self):
        self.legacy(target=False)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO deliveries VALUES ('old', 'd1', X'01', 'sig', 'event', 'reconciled')")
        with mock.patch.object(app_host.Store, '_validate_delivery_records', side_effect=app_host.HostError('stop')):
            with self.assertRaises(app_host.HostError):
                app_host.Store.adopt_legacy_offline(self.path, operator_attests_stopped_and_drained=True)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT sql FROM sqlite_master WHERE name='deliveries'").fetchone(),
                             (app_host._LEGACY_DELIVERY_SCHEMA,))
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='queue_adoption'").fetchone())
            self.assertEqual(db.execute('SELECT status FROM deliveries').fetchall(), [('reconciled',)])
        with self.assertRaises(app_host.HostError): app_host.Store(self.path)
        store = app_host.Store.adopt_legacy_offline(self.path, operator_attests_stopped_and_drained=True)
        self.assertTrue(store.enqueue('new', b'new', 'sig', 'event', 101, 43))
        self.assertIsNone(store.claim())  # The null-target tombstone is preserved.

    def test_legacy_callback_lock_must_be_available_before_adoption(self):
        self.legacy()
        lock = self.path + '.callback-lock'
        Path(lock).touch(mode=0o600)
        with closing(sqlite3.connect(lock, timeout=0)) as holder:
            holder.execute('BEGIN IMMEDIATE')
            with self.assertRaisesRegex(app_host.HostError, 'callback lock is busy'):
                app_host.Store.adopt_legacy_offline(self.path, operator_attests_stopped_and_drained=True)
            with closing(sqlite3.connect(self.path)) as db:
                self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='queue_adoption'").fetchone())
            holder.rollback()
        app_host.Store.adopt_legacy_offline(self.path, operator_attests_stopped_and_drained=True)

    def test_marker_checked_on_every_operation_after_open(self):
        store = self.fresh()
        self.assertTrue(store.enqueue('one', b'one', 'sig', 'event', 101, 42))
        self.assertEqual(store.claim()[0], 'one')
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('PRAGMA ignore_check_constraints=ON')
            db.execute('UPDATE queue_adoption SET version=2')
        for operation in (lambda: store.enqueue('two', b'two', 'sig', 'event', 101, 43),
                          store.claim, lambda: store.finish('one', 'needs_reconciliation'),
                          lambda: store.reconcile('one')):
            with self.assertRaises(app_host.HostError): operation()
        with self.assertRaises(app_host.HostError): app_host.Store(self.path)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute('SELECT status FROM deliveries').fetchall(), [('processing',)])

    def test_schema_changes_are_rejected_without_repair(self):
        store = self.fresh()
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('DROP INDEX deliveries_target_status')
            db.execute('CREATE INDEX deliveries_target_status ON deliveries(status)')
        with self.assertRaises(app_host.HostError): store.claim()
        with self.assertRaises(app_host.HostError): app_host.Store(self.path)

    def test_substituted_db_or_lock_symlink_is_rejected(self):
        for suffix in ('', '.callback-lock'):
            with self.subTest(suffix=suffix), tempfile.TemporaryDirectory() as directory:
                path = str(Path(directory) / 'queue.sqlite')
                store = app_host.Store.initialize_fresh_offline(path, operator_attests_new_and_reviewed=True)
                original = Path(path + suffix)
                moved = Path(path + suffix + '.moved')
                original.rename(moved)
                original.symlink_to(moved)
                with self.assertRaises(app_host.HostError):
                    if suffix:
                        with store.callback_lock(('test',)): pass
                    else:
                        store.claim()

    def test_substituted_db_or_lock_regular_file_is_rejected(self):
        for suffix in ('', '.callback-lock'):
            with self.subTest(suffix=suffix), tempfile.TemporaryDirectory() as directory:
                path = str(Path(directory) / 'queue.sqlite')
                store = app_host.Store.initialize_fresh_offline(path, operator_attests_new_and_reviewed=True)
                original = Path(path + suffix)
                moved = Path(path + suffix + '.moved')
                original.rename(moved)
                shutil.copy2(moved, original)
                with self.assertRaisesRegex(app_host.HostError, 'file was replaced'):
                    if suffix:
                        with store.callback_lock(('test',)): pass
                    else:
                        store.claim()

    def test_missing_database_on_restart_is_not_recreated(self):
        self.fresh()
        Path(self.path).unlink()
        with self.assertRaises(app_host.HostError): app_host.Store(self.path)
        with self.assertRaises(app_host.HostError): self.fresh()
        self.assertFalse(Path(self.path).exists())

    def test_interrupted_fresh_initialization_remains_unadopted(self):
        script = r'''
import signal, sys
sys.path.insert(0, sys.argv[1])
import app_host
def pause(path):
    print('files-created', flush=True)
    signal.pause()
app_host.Store._connect_path = staticmethod(pause)
app_host.Store.initialize_fresh_offline(sys.argv[2], operator_attests_new_and_reviewed=True)
'''
        proc = subprocess.Popen([sys.executable, '-c', script, str(ASSETS), self.path],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            ready, _, _ = select.select([proc.stdout], [], [], 5)
            self.assertTrue(ready)
            self.assertEqual(proc.stdout.readline().strip(), 'files-created')
        finally:
            proc.kill()
            proc.communicate(timeout=5)
        self.assertTrue(Path(self.path).exists())
        with self.assertRaises(app_host.HostError): app_host.Store(self.path)
        with self.assertRaises(app_host.HostError): self.fresh()

    def test_no_nofollow_support_and_leftover_sidecars_fail_closed(self):
        with mock.patch.object(app_host.os, 'O_NOFOLLOW', 0):
            with self.assertRaises(app_host.HostError): self.fresh()
        self.assertFalse(Path(self.path).exists())
        Path(self.path + '-wal').write_bytes(b'fixture')
        with self.assertRaises(app_host.HostError): self.fresh()
        self.assertEqual(Path(self.path + '-wal').read_bytes(), b'fixture')


if __name__ == '__main__':
    unittest.main()
