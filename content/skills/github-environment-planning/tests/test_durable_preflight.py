import contextlib
import dataclasses
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import select
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

ASSETS = Path(__file__).resolve().parents[1] / 'assets/release-protection'
sys.path.insert(0, str(ASSETS))
import durable_preflight
import preflight_evidence
import test_graph_evidence


class DurablePreflightTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = str(Path(self.tmp.name) / 'preflight.sqlite')
        self.fixture = test_graph_evidence.GraphEvidenceTests()
        self.fixture.setUp()
        self.fixture.cfg = preflight_evidence.graph_evidence.GraphConfig(**dataclasses.asdict(self.fixture.cfg))
        self.fixture.listing = preflight_evidence.graph_evidence.JobListing(**dataclasses.asdict(self.fixture.listing))
        self.fixture.read_workflow = self.fixture.read
        self.now = 100
        self.evidence = self.open(bootstrap=True)

    def open(self, *, bootstrap=False, cfg=None, reader=None):
        return durable_preflight.DurablePreflightEvidence(
            cfg or self.fixture.cfg, self.fixture.validate, (lambda: contextlib.nullcontext(reader() if reader else self.fixture)), self.path,
            clock=lambda: self.now, capacity=2, bootstrap=bootstrap)

    def test_reader_cleanup_failure_does_not_persist_evidence_or_pin(self):
        @contextlib.contextmanager
        def uncertain_reader():
            yield self.fixture
            raise RuntimeError('ambiguous revocation')

        self.evidence.reader_factory = uncertain_reader
        self.assertFalse(self.evidence.submit('authenticated-token'))
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM preflight_records').fetchone()[0], 0)
        self.evidence.reader_factory = lambda: contextlib.nullcontext(self.fixture)
        self.assertTrue(self.evidence.submit('authenticated-token'))
        self.evidence.reader_factory = uncertain_reader
        self.assertFalse(self.evidence.matches(self.fixture.snapshot))
        with sqlite3.connect(self.path) as db:
            payload = json.loads(db.execute('SELECT payload FROM preflight_records').fetchone()[0])
        self.assertIsNone(payload['protected_job_id'])
        self.assertIsNone(payload['protected_check_run_id'])

    def test_reopen_persists_pin_rejects_replay_and_does_not_store_token(self):
        self.assertTrue(self.evidence.submit('authenticated-token'))
        self.assertTrue(self.evidence.matches(self.fixture.snapshot))
        restarted = self.open()
        self.fixture.listing = dataclasses.replace(
            self.fixture.listing, jobs=(self.fixture.jobs[0], {**self.fixture.jobs[1], 'id': 9}))
        self.assertTrue(restarted.submit('authenticated-token'))
        self.assertFalse(restarted.matches(self.fixture.snapshot))
        self.assertNotIn(b'authenticated-token', Path(self.path).read_bytes())

    def test_reopen_rejects_changed_check_run_for_same_protected_job(self):
        self.assertTrue(self.evidence.submit('authenticated-token'))
        self.assertTrue(self.evidence.matches(self.fixture.snapshot))
        restarted = self.open()
        changed = {**self.fixture.jobs[1],
                   'check_run_url': 'https://api.github.com/repos/acme/project/check-runs/99'}
        self.fixture.listing = dataclasses.replace(
            self.fixture.listing, jobs=(self.fixture.jobs[0], changed))
        self.assertFalse(restarted.matches(self.fixture.snapshot))

    def test_expiry_tombstone_and_clock_high_water_survive_restart(self):
        self.assertTrue(self.evidence.submit('authenticated-token'))
        self.now = 110
        self.assertFalse(self.evidence.matches(self.fixture.snapshot))
        self.now = 100
        self.assertFalse(self.open().submit('authenticated-token'))
        self.now = 111
        self.fixture.claims.update(iat=110, nbf=110, exp=130)
        self.assertFalse(self.open().submit('authenticated-token'))
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM preflight_records').fetchone()[0], 1)

    def test_missing_existing_and_explicit_bootstrap_are_separate(self):
        with self.assertRaises(durable_preflight.DurablePreflightError):
            self.open(bootstrap=True)
        os.unlink(self.path)
        with self.assertRaises(durable_preflight.DurablePreflightError):
            self.open()
        self.assertFalse(Path(self.path).exists())

    def test_configuration_and_schema_changes_are_rejected(self):
        cfg = dataclasses.replace(self.fixture.cfg, default_ref='refs/heads/other')
        with self.assertRaises(durable_preflight.DurablePreflightError):
            self.open(cfg=cfg)
        with sqlite3.connect(self.path) as db:
            db.execute('CREATE TABLE unexpected (x INTEGER)')
        with self.assertRaises(durable_preflight.DurablePreflightError):
            self.open()

    def test_prior_record_without_separate_preflight_job_id_fails_closed(self):
        self.assertTrue(self.evidence.submit('authenticated-token'))
        with sqlite3.connect(self.path) as db:
            value = json.loads(db.execute('SELECT payload FROM preflight_records').fetchone()[0])
            del value['preflight_job_id']
            db.execute('UPDATE preflight_records SET payload=?',
                       (json.dumps(value, sort_keys=True, separators=(',', ':')),))
        reopened = self.open()
        self.assertFalse(reopened.matches(self.fixture.snapshot))
        self.assertFalse(reopened.submit('authenticated-token'))

    def test_prior_record_without_protected_check_run_id_fails_closed(self):
        self.assertTrue(self.evidence.submit('authenticated-token'))
        self.assertTrue(self.evidence.matches(self.fixture.snapshot))
        with sqlite3.connect(self.path) as db:
            value = json.loads(db.execute('SELECT payload FROM preflight_records').fetchone()[0])
            del value['protected_check_run_id']
            db.execute('UPDATE preflight_records SET payload=?',
                       (json.dumps(value, sort_keys=True, separators=(',', ':')),))
        reopened = self.open()
        self.assertFalse(reopened.matches(self.fixture.snapshot))
        self.assertFalse(reopened.submit('authenticated-token'))

    def test_record_with_only_one_protected_identity_fails_closed(self):
        self.assertTrue(self.evidence.submit('authenticated-token'))
        self.assertTrue(self.evidence.matches(self.fixture.snapshot))
        with sqlite3.connect(self.path) as db:
            value = json.loads(db.execute('SELECT payload FROM preflight_records').fetchone()[0])
            value['protected_check_run_id'] = None
            db.execute('UPDATE preflight_records SET payload=?',
                       (json.dumps(value, sort_keys=True, separators=(',', ':')),))
        self.assertFalse(self.open().matches(self.fixture.snapshot))

    def test_prior_configuration_without_api_origin_cannot_reopen(self):
        legacy = dataclasses.asdict(self.fixture.cfg)
        del legacy['api_origin']
        serialized = json.dumps({'config': legacy, 'capacity': 2}, sort_keys=True,
                                separators=(',', ':'), ensure_ascii=True).encode('ascii')
        legacy_digest = hashlib.sha256(b'issue-868/preflight-config/v1\0' + serialized).hexdigest()
        with sqlite3.connect(self.path) as db:
            db.execute('UPDATE preflight_meta SET config_digest=?', (legacy_digest,))
        with self.assertRaises(durable_preflight.DurablePreflightError):
            self.open()

    def test_two_instances_cannot_pin_different_jobs(self):
        self.assertTrue(self.evidence.submit('authenticated-token'))
        barrier = threading.Barrier(2)
        class Reader:
            def __init__(self, fixture, job_id):
                self.fixture = fixture
                self.job_id = job_id
            def list_jobs(self, run, attempt):
                barrier.wait(timeout=5)
                return dataclasses.replace(self.fixture.listing,
                    jobs=(self.fixture.jobs[0], {**self.fixture.jobs[1], 'id': self.job_id}))
        first = self.open(reader=lambda: Reader(self.fixture, 6))
        second = self.open(reader=lambda: Reader(self.fixture, 9))
        results = []
        threads = [threading.Thread(target=lambda item=item: results.append(item.matches(self.fixture.snapshot)))
                   for item in (first, second)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(8)
            self.assertFalse(thread.is_alive())
        self.assertEqual(sorted(results), [False, True])
        with sqlite3.connect(self.path) as db:
            row = db.execute('SELECT payload FROM preflight_records').fetchone()[0]
        self.assertTrue('"protected_job_id":6' in row or '"protected_job_id":9' in row)

    def test_separate_processes_cannot_pin_different_jobs(self):
        self.assertTrue(self.evidence.submit('authenticated-token'))
        script = '''
import contextlib, dataclasses, sys
sys.path.insert(0, sys.argv[1]); sys.path.insert(0, sys.argv[2])
import durable_preflight as d, preflight_evidence as p, test_graph_evidence as g
f = g.GraphEvidenceTests(); f.setUp()
f.cfg = p.graph_evidence.GraphConfig(**dataclasses.asdict(f.cfg))
f.listing = p.graph_evidence.JobListing(**dataclasses.asdict(f.listing))
class Reader:
    def list_jobs(self, run, attempt):
        print('ready', flush=True); sys.stdin.readline()
        return dataclasses.replace(f.listing, jobs=(f.jobs[0], {**f.jobs[1], 'id': int(sys.argv[4])}))
e = d.DurablePreflightEvidence(f.cfg, f.validate, lambda: contextlib.nullcontext(Reader()), sys.argv[3], clock=lambda: 100, capacity=2)
print('match=' + str(e.matches(f.snapshot)), flush=True)
'''
        processes = [subprocess.Popen([sys.executable, '-c', script, str(ASSETS), str(Path(__file__).parent),
                                       self.path, str(job_id)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, text=True) for job_id in (6, 9)]
        try:
            for process in processes:
                ready, _, _ = select.select([process.stdout], [], [], 10)
                self.assertTrue(ready, 'child did not reach graph refresh')
                self.assertEqual(process.stdout.readline().strip(), 'ready')
            for process in processes:
                process.stdin.write('\n')
                process.stdin.flush()
            results = []
            for process in processes:
                out, err = process.communicate(timeout=10)
                self.assertEqual(process.returncode, 0, err)
                results.append(out.strip())
            self.assertCountEqual(results, ['match=True', 'match=False'])
        finally:
            for process in processes:
                if process.poll() is None:
                    process.kill()
                    process.communicate()

    def test_final_observation_close_error_cannot_report_success(self):
        connect = self.evidence._connect
        count = 0
        class CloseFailure:
            def __init__(self, db):
                self.db = db
            def __getattr__(self, name):
                return getattr(self.db, name)
            def close(self):
                self.db.close()
                raise OSError('simulated close error after final commit')
        def connect_failing_final():
            nonlocal count
            count += 1
            db = connect()
            return CloseFailure(db) if count == 3 else db
        with mock.patch.object(self.evidence, '_connect', side_effect=connect_failing_final):
            self.assertFalse(self.evidence.submit('authenticated-token'))
        self.assertFalse(self.evidence.submit('authenticated-token'))

    def test_failed_expiry_commit_does_not_quarantine_other_processes(self):
        # Counterexample: local poison does not persist an observation that
        # failed to commit. A later instance can see the earlier watermark.
        self.assertTrue(self.evidence.submit('authenticated-token'))
        self.assertTrue(self.evidence.matches(self.fixture.snapshot))
        connect = self.evidence._connect
        class FailingCommit:
            def __init__(self, db):
                self.db = db
            def __getattr__(self, name):
                return getattr(self.db, name)
            def commit(self):
                raise OSError('simulated commit failure before commit')
        self.now = 110
        with mock.patch.object(self.evidence, '_connect', side_effect=lambda: FailingCommit(connect())):
            self.assertFalse(self.evidence.matches(self.fixture.snapshot))
        self.now = 100
        self.assertTrue(self.open().matches(self.fixture.snapshot))

    def test_uncertain_commit_denies_and_restart_preserves_possible_pin(self):
        self.assertTrue(self.evidence.submit('authenticated-token'))
        lock_type = durable_preflight._DatabaseLock
        original = lock_type.__exit__
        calls = 0
        def fail_after_commit(lock, *args):
            nonlocal calls
            result = original(lock, *args)
            calls += 1
            if calls == 2:
                lock.owner._unavailable = True
                raise OSError('simulated lost commit response')
            return result
        with mock.patch.object(lock_type, '__exit__', fail_after_commit):
            self.assertFalse(self.evidence.matches(self.fixture.snapshot))
        self.assertFalse(self.evidence.matches(self.fixture.snapshot))
        restarted = self.open()
        self.fixture.listing = dataclasses.replace(
            self.fixture.listing, jobs=(self.fixture.jobs[0], {**self.fixture.jobs[1], 'id': 9}))
        self.assertFalse(restarted.matches(self.fixture.snapshot))

    def test_old_valid_snapshot_can_erase_pin_without_external_anchor(self):
        self.assertTrue(self.evidence.submit('authenticated-token'))
        backup = str(Path(self.tmp.name) / 'old.sqlite')
        with sqlite3.connect(self.path) as source, sqlite3.connect(backup) as dest:
            source.backup(dest)
        self.assertTrue(self.evidence.matches(self.fixture.snapshot))
        with sqlite3.connect(backup) as source, sqlite3.connect(self.path) as dest:
            source.backup(dest)
        self.fixture.listing = dataclasses.replace(
            self.fixture.listing, jobs=(self.fixture.jobs[0], {**self.fixture.jobs[1], 'id': 9}))
        # Counterexample, not a qualified control: a valid restore erases the pin.
        self.assertTrue(self.open().matches(self.fixture.snapshot))


if __name__ == '__main__':
    unittest.main()
