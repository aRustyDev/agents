import os
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import unittest

ASSETS = Path(__file__).resolve().parents[1] / 'assets/release-protection'
sys.path.insert(0, str(ASSETS))
import experimental_checkpoint as checkpoint
import experimental_checkpoint_lock as lock


DOMAIN = 'a' * 64
TARGET = checkpoint.Target('callback', 101, 'release', 'approve', 42, 1, 100, 6)
SNAPSHOT = (b'queue', b'other-security-state')
DIGEST = checkpoint.snapshot_digest(SNAPSHOT)


class Authority:
    def __init__(self):
        self.record = checkpoint.Record(DOMAIN, 1, 'settled', DIGEST)
        self.reads = 0

    def read(self):
        self.reads += 1
        return self.record

    def compare_and_swap(self, expected, replacement):
        if self.record != expected:
            return False
        self.record = replacement
        return True


class LockTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = os.path.realpath(str(Path(self.temp.name) / 'checkpoint.lock'))
        self.authority = Authority()
        self.control = lock.SerializedCheckpoint(
            checkpoint.Checkpoint(self.authority, lambda: SNAPSHOT, DOMAIN, repository_id=101), self.path)

    def child(self, mode):
        source = '''
import sys
sys.path.insert(0, sys.argv[1])
import experimental_checkpoint as cp
import experimental_checkpoint_lock as lk
d = 'a' * 64
TARGET = cp.Target('callback', 101, 'release', 'approve', 42, 1, 100, 6)
s = (b'queue', b'other-security-state')
digest = cp.snapshot_digest(s)
mode = sys.argv[3]
class Authority:
    def __init__(self):
        self.record = cp.Record(d, 1, 'settled', digest) if mode == 'run' else cp.Record(d, 2, 'intent', digest, 'f' * 32, TARGET)
    def read(self): return self.record
    def compare_and_swap(self, expected, replacement):
        if self.record != expected: return False
        self.record = replacement
        return True
def hold():
    print('held', flush=True)
    sys.stdin.readline()
class Verifier:
    def verify(self, *args): hold()
authority = Authority()
wrapped = lk.SerializedCheckpoint(cp.Checkpoint(authority, lambda:s, d, repository_id=101), sys.argv[2])
if mode == 'run': wrapped.run(TARGET, hold)
else: wrapped.recover(authority.record, None, Verifier())
'''
        child = subprocess.Popen([sys.executable, '-c', source, str(ASSETS), self.path, mode],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 text=True)
        self.addCleanup(lambda: child.kill() if child.poll() is None else None)
        ready, _, _ = select.select([child.stdout], [], [], 10)
        self.assertTrue(ready, 'child failed to acquire lock')
        self.assertEqual(child.stdout.readline().strip(), 'held')
        return child

    def release(self, child):
        child.stdin.write('\n')
        child.stdin.flush()
        self.assertEqual(child.wait(timeout=10), 0)
        child.stdin.close()
        child.stdout.close()
        child.stderr.close()

    def test_action_lock_blocks_other_process_run_and_recovery_before_authority_read(self):
        child = self.child('run')
        try:
            with self.assertRaises(lock.LockError):
                self.control.run(TARGET, lambda: self.fail('competing action ran'))
            with self.assertRaises(lock.LockError):
                self.control.recover(None, None, None)
            self.assertEqual(self.authority.reads, 0)
        finally:
            self.release(child)
        self.assertEqual(self.control.run(TARGET, lambda: 'ran after lock release'), 'ran after lock release')

    def test_recovery_lock_blocks_other_process_action(self):
        child = self.child('recover')
        try:
            with self.assertRaises(lock.LockError):
                self.control.run(TARGET, lambda: self.fail('action raced recovery'))
            self.assertEqual(self.authority.reads, 0)
        finally:
            self.release(child)

    def test_action_exception_releases_local_lock_but_retains_intent(self):
        def fail():
            raise OSError('simulated unknown side effect')
        with self.assertRaises(OSError):
            self.control.run(TARGET, fail)
        with self.assertRaises(checkpoint.CheckpointError):
            self.control.run(TARGET, lambda: self.fail('intent must remain unresolved'))
        self.assertEqual(self.authority.record.phase, 'intent')

    def test_crash_releases_lock_but_an_existing_intent_blocks_restart(self):
        # This file is a durable test double, not an independent authority.
        marker = os.path.join(self.temp.name, 'simulated-authority')
        source = '''
import os,sys
sys.path.insert(0,sys.argv[1])
import experimental_checkpoint as cp
import experimental_checkpoint_lock as lk
domain='a'*64
TARGET=cp.Target('callback',101,'release','approve',42,1,100,6)
snapshot=(b'queue',b'other-security-state')
digest=cp.snapshot_digest(snapshot)
class Authority:
    def read(self): return cp.Record(domain,1,'settled',digest)
    def compare_and_swap(self, expected, replacement):
        with open(sys.argv[3],'w') as f:
            f.write(replacement.operation)
            f.flush()
            os.fsync(f.fileno())
        return True
control=lk.SerializedCheckpoint(cp.Checkpoint(Authority(),lambda:snapshot,domain,repository_id=101),sys.argv[2])
control.run(TARGET, lambda:os._exit(37))
'''
        result = subprocess.run([sys.executable, '-c', source, str(ASSETS), self.path, marker],
                                capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 37)
        operation = Path(marker).read_text()
        self.assertEqual(len(operation), 32)
        self.authority.record = checkpoint.Record(DOMAIN, 2, 'intent', DIGEST, operation, TARGET)
        with self.assertRaises(checkpoint.CheckpointError):
            self.control.run(TARGET, lambda: self.fail('crash intent must block restart'))
        self.assertEqual(self.authority.reads, 1)

    def test_rejects_insecure_or_aliased_lock_path(self):
        cp = checkpoint.Checkpoint(self.authority, lambda: SNAPSHOT, DOMAIN, repository_id=101)
        with self.assertRaises(lock.LockError):
            lock.SerializedCheckpoint(cp, 'relative.lock')
        Path(self.path).touch(mode=0o666)
        os.chmod(self.path, 0o666)
        with self.assertRaises(lock.LockError):
            self.control.run(TARGET, lambda: self.fail('insecure lock accepted'))
        os.unlink(self.path)
        target = Path(self.temp.name) / 'other'
        target.touch(mode=0o600)
        os.symlink(target, self.path)
        with self.assertRaises(lock.LockError):
            lock.SerializedCheckpoint(cp, self.path)


if __name__ == '__main__':
    unittest.main()
