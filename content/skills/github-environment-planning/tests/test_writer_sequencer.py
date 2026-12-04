import os
import contextlib
from pathlib import Path
import select
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock


ASSETS = Path(__file__).resolve().parents[1] / 'assets/release-protection'
sys.path.insert(0, str(ASSETS))
import writer_sequencer


class WriterSequencerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = str(Path(self.temp.name) / 'sequencer.sqlite')
        self.sequencer = writer_sequencer.WriterSequencer.initialize_fresh_offline(
            self.path, operator_attests_new_and_reviewed=True)

    def test_missing_unmarked_and_interrupted_initialization_fail_closed(self):
        path = str(Path(self.temp.name) / 'new.sqlite')
        with self.assertRaises(writer_sequencer.SequencerError):
            writer_sequencer.WriterSequencer(path)
        with self.assertRaises(writer_sequencer.SequencerError):
            writer_sequencer.WriterSequencer.initialize_fresh_offline(path, operator_attests_new_and_reviewed=False)
        # A crash after exclusive creation leaves unmarked files, never a new history.
        Path(path).touch(mode=0o600)
        Path(path + '.lock').touch(mode=0o600)
        with self.assertRaises(writer_sequencer.SequencerError):
            writer_sequencer.WriterSequencer(path)
        with self.assertRaises(writer_sequencer.SequencerError):
            writer_sequencer.WriterSequencer.initialize_fresh_offline(path, operator_attests_new_and_reviewed=True)
        with self.assertRaises(writer_sequencer.SequencerError):
            writer_sequencer.WriterSequencer.adopt_legacy_offline(path, operator_attests_stopped_and_drained=True)

    def test_explicit_legacy_adoption_preserves_all_records_and_barriers(self):
        path = str(Path(self.temp.name) / 'legacy.sqlite')
        with contextlib.closing(sqlite3.connect(path)) as db, db:
            db.execute(writer_sequencer._TABLE)
            db.execute(writer_sequencer._INDEX)
            db.executemany('INSERT INTO operations VALUES (?, ?, ?)', [
                ('a' * 32, 'callback', 'reconciled_applied'),
                ('b' * 32, 'mutation', 'uncertain')])
        Path(path).chmod(0o600)
        Path(path + '.lock').touch(mode=0o600)
        with self.assertRaises(writer_sequencer.SequencerError):
            writer_sequencer.WriterSequencer(path)
        with self.assertRaises(writer_sequencer.SequencerError):
            writer_sequencer.WriterSequencer.adopt_legacy_offline(path, operator_attests_stopped_and_drained=False)
        seq = writer_sequencer.WriterSequencer.adopt_legacy_offline(path, operator_attests_stopped_and_drained=True)
        self.assertEqual(seq.unresolved(), ('b' * 32, 'mutation', 'uncertain'))
        with contextlib.closing(sqlite3.connect(path)) as db:
            self.assertEqual(db.execute('SELECT id, kind, state FROM operations ORDER BY id').fetchall(), [
                ('a' * 32, 'callback', 'reconciled_applied'), ('b' * 32, 'mutation', 'uncertain')])
        with self.assertRaises(writer_sequencer.SequencerError):
            seq.run('callback', lambda: self.fail('unresolved legacy barrier'))

    def test_enrollment_is_checked_after_open_and_before_every_transition(self):
        self.sequencer.run('mutation', lambda: None)
        operation_id = self.sequencer.unresolved()[0]
        with contextlib.closing(sqlite3.connect(self.path)) as db, db:
            db.execute('DELETE FROM sequencer_enrollment')
        with self.assertRaises(writer_sequencer.SequencerError):
            self.sequencer.unresolved()
        with self.assertRaises(writer_sequencer.SequencerError):
            self.sequencer.reconcile(operation_id, 'applied')
        with self.assertRaises(writer_sequencer.SequencerError):
            self.sequencer.run('callback', lambda: self.fail('unmarked action'))
        with self.assertRaises(writer_sequencer.SequencerError):
            writer_sequencer.WriterSequencer(self.path)
        with contextlib.closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute('SELECT state FROM operations').fetchone(), ('awaiting_reconciliation',))

    def test_legacy_adoption_transaction_rolls_back_on_validation_failure(self):
        path = str(Path(self.temp.name) / 'legacy-interrupted.sqlite')
        with contextlib.closing(sqlite3.connect(path)) as db, db:
            db.execute(writer_sequencer._TABLE)
            db.execute(writer_sequencer._INDEX)
            db.execute("INSERT INTO operations VALUES (?, 'callback', 'uncertain')", ('d' * 32,))
        Path(path).chmod(0o600)
        Path(path + '.lock').touch(mode=0o600)
        validate = writer_sequencer.WriterSequencer._validate
        def fail_after_marker(db, *, legacy=False):
            if not legacy:
                raise writer_sequencer.SequencerError('simulated interrupted adoption')
            return validate(db, legacy=True)
        with mock.patch.object(writer_sequencer.WriterSequencer, '_validate', side_effect=fail_after_marker):
            with self.assertRaises(writer_sequencer.SequencerError):
                writer_sequencer.WriterSequencer.adopt_legacy_offline(path, operator_attests_stopped_and_drained=True)
        with contextlib.closing(sqlite3.connect(path)) as db:
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='sequencer_enrollment'").fetchone())
            self.assertEqual(db.execute('SELECT state FROM operations').fetchone(), ('uncertain',))
        with self.assertRaises(writer_sequencer.SequencerError):
            writer_sequencer.WriterSequencer(path)

    def test_locked_sequencer_cannot_be_adopted_as_legacy(self):
        with self.sequencer._exclusive():
            with self.assertRaises(writer_sequencer.SequencerError):
                writer_sequencer.WriterSequencer.adopt_legacy_offline(
                    self.path, operator_attests_stopped_and_drained=True)

    def test_database_substitution_after_open_cannot_mutate_another_store(self):
        other_path = str(Path(self.temp.name) / 'other.sqlite')
        other = writer_sequencer.WriterSequencer.initialize_fresh_offline(
            other_path, operator_attests_new_and_reviewed=True)
        original = Path(self.path)
        saved = Path(self.temp.name) / 'saved.sqlite'
        original.rename(saved)
        original.symlink_to(other_path)
        with self.assertRaises(writer_sequencer.SequencerError):
            self.sequencer.run('mutation', lambda: self.fail('substituted database'))
        self.assertIsNone(other.unresolved())
        original.unlink()
        # A different regular marked file is also not the opened database.
        Path(other_path).rename(original)
        with self.assertRaises(writer_sequencer.SequencerError):
            self.sequencer.run('mutation', lambda: self.fail('replaced database'))

    def test_lock_substitution_after_open_is_rejected(self):
        lock = Path(self.path + '.lock')
        lock.rename(Path(self.temp.name) / 'saved.lock')
        lock.touch(mode=0o600)
        with self.assertRaises(writer_sequencer.SequencerError):
            self.sequencer.run('mutation', lambda: self.fail('replaced lock'))

    def child(self, source):
        return subprocess.Popen([sys.executable, '-c', source, str(ASSETS), self.path],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True)

    def test_callback_and_mutation_exclude_each_other_across_processes(self):
        source = ("import sys; sys.path.insert(0,sys.argv[1]); import writer_sequencer as w; "
                  "s=w.WriterSequencer(sys.argv[2]); "
                  "s.run('callback', lambda: (print('ready',flush=True),sys.stdin.readline()))")
        child = self.child(source)
        self.addCleanup(lambda: child.kill() if child.poll() is None else None)
        ready, _, _ = select.select([child.stdout], [], [], 10)
        self.assertTrue(ready, 'Child did not acquire the sequencer')
        self.assertEqual(child.stdout.readline().strip(), 'ready')
        operation = self.sequencer.unresolved()
        self.assertEqual(operation[1:], ('callback', 'active'))
        with self.assertRaises(writer_sequencer.SequencerError):
            self.sequencer.run('mutation', lambda: self.fail('must not run'))
        with self.assertRaises(writer_sequencer.SequencerError):
            self.sequencer.reconcile(operation[0], 'applied')
        child.stdin.write('\n')
        child.stdin.flush()
        self.assertEqual(child.wait(timeout=10), 0)
        child.stdin.close()
        child.stdout.close()
        child.stderr.close()
        operation_id, kind, state = self.sequencer.unresolved()
        self.assertEqual((kind, state), ('callback', 'awaiting_reconciliation'))
        with self.assertRaises(writer_sequencer.SequencerError):
            self.sequencer.run('mutation', lambda: self.fail('must not run'))
        with self.assertRaises(writer_sequencer.SequencerError):
            self.sequencer.reconcile(operation_id, 'unknown')
        self.assertEqual(self.sequencer.unresolved()[0], operation_id)
        self.sequencer.reconcile(operation_id, 'applied')
        self.assertEqual(self.sequencer.run('mutation', lambda: 'done'), 'done')

    def test_crash_keeps_reservation_after_restart_until_operator_reconciles(self):
        source = ("import os,sys; sys.path.insert(0,sys.argv[1]); import writer_sequencer as w; "
                  "w.WriterSequencer(sys.argv[2]).run('callback',lambda:os._exit(17))")
        result = subprocess.run([sys.executable, '-c', source, str(ASSETS), self.path],
                                capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 17)
        restarted = writer_sequencer.WriterSequencer(self.path)
        operation_id, kind, state = restarted.unresolved()
        self.assertEqual((kind, state), ('callback', 'active'))
        with self.assertRaises(writer_sequencer.SequencerError):
            restarted.run('mutation', lambda: self.fail('must not run'))
        with self.assertRaises(writer_sequencer.SequencerError):
            restarted.reconcile('0' * 32, 'applied')
        restarted.reconcile(operation_id, 'applied')
        self.assertIsNone(restarted.unresolved())
        self.assertEqual(restarted.run('mutation', lambda: 'done'), 'done')
        with self.assertRaises(writer_sequencer.SequencerError):
            restarted.reconcile(operation_id, 'applied')

    def test_applied_mutation_with_held_response_keeps_cooperating_callbacks_blocked(self):
        # The marker models a provider-side success before the caller receives
        # its response; it does not establish AWS in-flight request semantics.
        marker = Path(self.temp.name) / 'provider-applied'
        source = (
            "import sys\n"
            "from pathlib import Path\n"
            "sys.path.insert(0, sys.argv[1])\n"
            "import writer_sequencer as w\n"
            "s = w.WriterSequencer(sys.argv[2])\n"
            "def action():\n"
            "    (Path(sys.argv[2]).parent / 'provider-applied').write_text('applied')\n"
            "    print('provider response held', flush=True)\n"
            "    if sys.stdin.readline() != 'release\\n': raise RuntimeError('not released')\n"
            "    return 'provider success'\n"
            "if s.run('mutation', action) != 'provider success': raise RuntimeError('bad result')\n"
        )
        child = self.child(source)

        def cleanup_child():
            if child.poll() is None:
                child.kill()
                child.wait(timeout=10)
            for stream in (child.stdin, child.stdout, child.stderr):
                stream.close()

        self.addCleanup(cleanup_child)
        ready, _, _ = select.select([child.stdout], [], [], 10)
        self.assertTrue(ready, 'Mutation did not reach the held response')
        self.assertEqual(child.stdout.readline().strip(), 'provider response held')
        self.assertEqual(marker.read_text(), 'applied')
        operation_id, kind, state = self.sequencer.unresolved()
        self.assertEqual((kind, state), ('mutation', 'active'))
        with self.assertRaises(writer_sequencer.SequencerError):
            self.sequencer.run('callback', lambda: self.fail('callback must not run'))
        with self.assertRaises(writer_sequencer.SequencerError):
            self.sequencer.reconcile(operation_id, 'applied')

        child.stdin.write('release\n')
        child.stdin.flush()
        self.assertEqual(child.wait(timeout=10), 0)
        self.assertEqual(self.sequencer.unresolved(), (operation_id, 'mutation', 'awaiting_reconciliation'))
        with self.assertRaises(writer_sequencer.SequencerError):
            self.sequencer.run('callback', lambda: self.fail('callback must await reconciliation'))
        self.sequencer.reconcile(operation_id, 'applied')
        self.assertEqual(self.sequencer.run('callback', lambda: 'allowed'), 'allowed')

    def test_simulated_database_rollback_can_erase_unresolved_barrier(self):
        # Counterexample: local schema checks cannot detect restoration of a
        # previously valid database. This does not qualify the sequencer.
        old_database = Path(self.path).read_bytes()
        def unknown_callback():
            raise OSError('simulated lost response')
        with self.assertRaises(OSError):
            self.sequencer.run('callback', unknown_callback)
        self.assertEqual(self.sequencer.unresolved()[1:], ('callback', 'uncertain'))
        Path(self.path).write_bytes(old_database)
        restarted = writer_sequencer.WriterSequencer(self.path)
        self.assertIsNone(restarted.unresolved())
        self.assertEqual(restarted.run('mutation', lambda: 'simulated direct acceptance'),
                         'simulated direct acceptance')

    def test_exceptions_and_lost_response_remain_uncertain(self):
        for kind in ('callback', 'mutation'):
            with self.subTest(kind=kind):
                calls = []
                def action():
                    calls.append('possibly-applied')
                    raise OSError('outcome unknown')
                with self.assertRaises(OSError):
                    self.sequencer.run(kind, action)
                operation_id, stored_kind, state = self.sequencer.unresolved()
                self.assertEqual((stored_kind, state), (kind, 'uncertain'))
                with self.assertRaises(writer_sequencer.SequencerError):
                    self.sequencer.run('callback', lambda: self.fail('must not retry'))
                self.assertEqual(calls, ['possibly-applied'])
                self.sequencer.reconcile(operation_id, 'not_applied')

    def test_action_context_exit_failure_retains_uncertain_state(self):
        @contextlib.contextmanager
        def failing_cleanup():
            yield
            raise RuntimeError('outcome could not be settled')
        def action():
            with failing_cleanup():
                pass
        with self.assertRaises(RuntimeError):
            self.sequencer.run('callback', action)
        self.assertEqual(self.sequencer.unresolved()[1:], ('callback', 'uncertain'))

    def test_unlock_failure_keeps_active_barrier_after_restart(self):
        original = writer_sequencer.fcntl.flock
        def fail_unlock(fd, operation):
            if operation == writer_sequencer.fcntl.LOCK_UN:
                raise OSError('simulated unlock failure')
            return original(fd, operation)
        with mock.patch.object(writer_sequencer.fcntl, 'flock', side_effect=fail_unlock):
            with self.assertRaises(OSError):
                self.sequencer.run('callback', lambda: 'settled')
        restarted = writer_sequencer.WriterSequencer(self.path)
        self.assertEqual(restarted.unresolved()[1:], ('callback', 'active'))
        with self.assertRaises(writer_sequencer.SequencerError):
            restarted.run('mutation', lambda: self.fail('must not run'))

    def test_descriptor_close_failure_keeps_active_barrier_after_restart(self):
        original_close = writer_sequencer.os.close
        def fail_close(fd):
            original_close(fd)
            raise OSError('simulated close failure')
        with mock.patch.object(writer_sequencer.os, 'close', side_effect=fail_close):
            with self.assertRaises(OSError):
                self.sequencer.run('callback', lambda: 'settled')
        restarted = writer_sequencer.WriterSequencer(self.path)
        self.assertEqual(restarted.unresolved()[1:], ('callback', 'active'))
        with self.assertRaises(writer_sequencer.SequencerError):
            restarted.run('mutation', lambda: self.fail('must not run'))

    def test_active_row_blocks_writer_between_unlock_and_finalization(self):
        at_finalization = threading.Event()
        allow_finalization = threading.Event()
        result = []
        original_finish = self.sequencer._finish
        def delayed_finish(operation_id, state):
            if state == 'awaiting_reconciliation':
                at_finalization.set()
                if not allow_finalization.wait(5):
                    raise RuntimeError('test did not release finalization')
            return original_finish(operation_id, state)
        def run_callback():
            try:
                result.append(self.sequencer.run('callback', lambda: 'settled'))
            except Exception as exc:
                result.append(exc)
        with mock.patch.object(self.sequencer, '_finish', side_effect=delayed_finish):
            thread = threading.Thread(target=run_callback)
            thread.start()
            self.addCleanup(allow_finalization.set)
            self.assertTrue(at_finalization.wait(5))
            self.assertEqual(self.sequencer.unresolved()[1:], ('callback', 'active'))
            with self.assertRaises(writer_sequencer.SequencerError):
                self.sequencer.run('mutation', lambda: self.fail('must not run'))
            allow_finalization.set()
            thread.join(timeout=5)
            self.assertFalse(thread.is_alive())
        self.assertEqual(result, ['settled'])
        self.assertEqual(self.sequencer.unresolved()[1:], ('callback', 'awaiting_reconciliation'))

    def test_simulated_error_after_database_commit_preserves_barrier(self):
        original_finish = self.sequencer._finish
        def commit_then_error(operation_id, state):
            original_finish(operation_id, state)
            if state == 'awaiting_reconciliation':
                raise sqlite3.OperationalError('simulated post-commit error')
        # This models an ambiguous local finalization outcome. The caller must
        # not infer from an error that the remote callback did not run.
        with mock.patch.object(self.sequencer, '_finish', side_effect=commit_then_error):
            with self.assertRaises(sqlite3.OperationalError):
                self.sequencer.run('callback', lambda: 'settled')
        restarted = writer_sequencer.WriterSequencer(self.path)
        operation_id, kind, state = restarted.unresolved()
        self.assertEqual((kind, state), ('callback', 'awaiting_reconciliation'))
        with self.assertRaises(writer_sequencer.SequencerError):
            restarted.run('mutation', lambda: self.fail('must not run'))
        restarted.reconcile(operation_id, 'applied')

    def test_simulated_error_before_database_commit_preserves_barrier(self):
        def fail_before_commit(operation_id, state):
            raise sqlite3.OperationalError('simulated pre-commit failure')
        with mock.patch.object(self.sequencer, '_finish', side_effect=fail_before_commit):
            with self.assertRaises(sqlite3.OperationalError):
                self.sequencer.run('callback', lambda: 'settled')
        restarted = writer_sequencer.WriterSequencer(self.path)
        operation_id, kind, state = restarted.unresolved()
        self.assertEqual((kind, state), ('callback', 'active'))
        with self.assertRaises(writer_sequencer.SequencerError):
            restarted.run('mutation', lambda: self.fail('must not run'))
        restarted.reconcile(operation_id, 'applied')

    def test_private_files_and_unsafe_inputs_are_rejected(self):
        with self.assertRaises(writer_sequencer.SequencerError):
            self.sequencer.run('other', lambda: None)
        with self.assertRaises(writer_sequencer.SequencerError):
            self.sequencer.reconcile('bad', 'applied')
        unsafe = Path(self.temp.name) / 'unsafe'
        unsafe.mkdir(mode=0o777)
        unsafe.chmod(0o777)
        with self.assertRaises(writer_sequencer.SequencerError):
            writer_sequencer.WriterSequencer(unsafe / 'state.sqlite')
        unsafe.chmod(0o755)
        with self.assertRaises(writer_sequencer.SequencerError):
            writer_sequencer.WriterSequencer(unsafe / 'state.sqlite')
        link = Path(self.temp.name) / 'link.sqlite'
        link.symlink_to(self.path)
        with self.assertRaises(writer_sequencer.SequencerError):
            writer_sequencer.WriterSequencer(link)
        self.assertEqual(os.stat(self.path).st_mode & 0o777, 0o600)

    def test_unknown_persisted_state_fails_closed(self):
        path = str(Path(self.temp.name) / 'invalid.sqlite')
        with sqlite3.connect(path) as db:
            db.execute('CREATE TABLE operations (id TEXT PRIMARY KEY, kind TEXT NOT NULL, state TEXT NOT NULL)')
            db.execute("INSERT INTO operations VALUES ('x', 'callback', 'unknown')")
        Path(path).chmod(0o600)
        with self.assertRaises(writer_sequencer.SequencerError):
            writer_sequencer.WriterSequencer(path)

    def test_previous_schema_is_not_migrated_automatically(self):
        path = str(Path(self.temp.name) / 'previous.sqlite')
        previous_table = writer_sequencer._TABLE.replace(
            "'active', 'uncertain', 'awaiting_reconciliation'", "'active', 'uncertain', 'complete'")
        previous_index = writer_sequencer._INDEX.replace(
            "'active', 'uncertain', 'awaiting_reconciliation'", "'active', 'uncertain'")
        with sqlite3.connect(path) as db:
            db.execute(previous_table)
            db.execute(previous_index)
            db.execute("INSERT INTO operations VALUES (?, 'callback', 'complete')", ('a' * 32,))
        Path(path).chmod(0o600)
        with self.assertRaises(writer_sequencer.SequencerError):
            writer_sequencer.WriterSequencer(path)
        with sqlite3.connect(path) as db:
            self.assertEqual(db.execute('SELECT id, state FROM operations').fetchall(), [('a' * 32, 'complete')])

    def test_nullable_legacy_rows_and_duplicate_ids_fail_closed(self):
        cases = [
            [('a' * 32, None, 'active')],
            [('b' * 32, 'callback', None)],
            [(None, 'callback', 'active')],
            [('x', 'callback', 'active')],
            [('c' * 32, 'callback', 'active'), ('c' * 32, 'mutation', 'complete')],
        ]
        for number, records in enumerate(cases):
            with self.subTest(number=number):
                path = str(Path(self.temp.name) / f'legacy-{number}.sqlite')
                with sqlite3.connect(path) as db:
                    db.execute('CREATE TABLE operations (id TEXT, kind TEXT, state TEXT)')
                    db.executemany('INSERT INTO operations VALUES (?, ?, ?)', records)
                Path(path).chmod(0o600)
                with self.assertRaises(writer_sequencer.SequencerError):
                    writer_sequencer.WriterSequencer(path)

    def test_conflicting_unsettled_rows_fail_closed(self):
        path = str(Path(self.temp.name) / 'conflict.sqlite')
        with sqlite3.connect(path) as db:
            db.execute(writer_sequencer._TABLE)
            db.executemany('INSERT INTO operations VALUES (?, ?, ?)',
                           [('a' * 32, 'callback', 'active'), ('b' * 32, 'mutation', 'uncertain')])
        Path(path).chmod(0o600)
        with self.assertRaises(writer_sequencer.SequencerError):
            writer_sequencer.WriterSequencer(path)

    def test_changed_unique_index_is_rejected_before_action(self):
        with sqlite3.connect(self.path) as db:
            db.execute('DROP INDEX one_unsettled_operation')
            db.execute('CREATE INDEX one_unsettled_operation ON operations(kind)')
        with self.assertRaises(writer_sequencer.SequencerError):
            self.sequencer.run('callback', lambda: self.fail('must not run'))
        with self.assertRaises(writer_sequencer.SequencerError):
            writer_sequencer.WriterSequencer(self.path)

    def test_malformed_id_in_compatible_schema_is_rejected(self):
        with sqlite3.connect(self.path) as db:
            db.execute('PRAGMA ignore_check_constraints = ON')
            db.execute("INSERT INTO operations VALUES ('bad', 'callback', 'complete')")
        with self.assertRaises(writer_sequencer.SequencerError):
            self.sequencer.run('mutation', lambda: self.fail('must not run'))


if __name__ == '__main__':
    unittest.main()
