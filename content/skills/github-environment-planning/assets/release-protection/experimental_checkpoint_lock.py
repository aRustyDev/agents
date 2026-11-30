"""Local serialization for the experimental checkpoint; not a qualified fence.

Every process that can alter included state must use the same private lock path,
on one host and a filesystem with working flock semantics. The lock directory
and its ancestors must be protected from replacement. This lock is not an
independent authority, cannot stop out-of-band writers, and does not settle
GitHub requests. A process can die after sending a request; the lock being free
does not prove that request cannot later take effect. Recovery still requires
an independently qualified verifier and authority.

This wrapper is experimental and is not wired into host or writer entrypoints.
"""

from contextlib import contextmanager
import fcntl
import os
import stat

import experimental_checkpoint


class LockError(RuntimeError):
    """The local serialization boundary is unavailable."""


class SerializedCheckpoint:
    """Hold a shared local lock across each whole checkpoint operation.

    The lock also spans verification and CAS during recovery; this prevents a
    participating local worker from running concurrently. It does not provide
    the verifier's required proof of external settlement or old actor isolation.
    """

    def __init__(self, checkpoint, lock_path):
        if not isinstance(checkpoint, experimental_checkpoint.Checkpoint):
            raise LockError('Invalid checkpoint')
        if (not isinstance(lock_path, str) or not os.path.isabs(lock_path)
                or lock_path != os.path.realpath(lock_path)):
            raise LockError('Lock path must be absolute and canonical')
        self._checkpoint = checkpoint
        self._path = lock_path

    @contextmanager
    def _exclusive(self):
        try:
            parent = os.stat(os.path.dirname(self._path), follow_symlinks=False)
            if (not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.geteuid()
                    or parent.st_mode & 0o077):
                raise LockError('Lock directory must be private')
            fd = os.open(self._path, os.O_CREAT | os.O_RDWR | getattr(os, 'O_NOFOLLOW', 0), 0o600)
        except OSError as exc:
            raise LockError('Lock unavailable') from exc
        try:
            info = os.fstat(fd)
            path_info = os.stat(self._path, follow_symlinks=False)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                    or info.st_mode & 0o077 or info.st_nlink != 1
                    or (info.st_dev, info.st_ino) != (path_info.st_dev, path_info.st_ino)):
                raise LockError('Lock must be a private regular file')
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise LockError('A cooperating checkpoint operation is active') from exc
            try:
                yield
            finally:
                fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)

    def run(self, target, action):
        with self._exclusive():
            return self._checkpoint.run(target, action)

    def recover(self, expected, evidence, verifier):
        with self._exclusive():
            return self._checkpoint.recover(expected, evidence, verifier)

    def recover_with_history(self, expected, outcome, evidence, verifier):
        """Commit reviewed history recovery under this checkpoint's lock.

        The verifier is independently trusted to establish remote settlement
        and quiescence. Local exclusion is not proof that a delayed request or
        a noncooperating writer cannot act.
        """
        import experimental_history_authority
        authority = self._checkpoint._authority
        if type(authority) is not experimental_history_authority.HistoryAuthority:
            raise LockError('A history authority is required')
        with self._exclusive():
            if self._checkpoint._read() != expected:
                raise LockError('Recovery intent changed or absent')
            return authority._recover(expected, self._checkpoint._snapshot, outcome, evidence, verifier)
