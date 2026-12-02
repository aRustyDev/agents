"""Capture the runner's controller event as data, without networking.

The caller must pin this code and the event path in a protected controller job,
exclude candidate-controlled execution and writers, and independently prove
that the runner event and graph are authentic. Environment variables and file
contents are assertions, not proof of origin. This helper does not read or
transmit an OIDC token, grant authority, or supply replay protection.
"""
from dataclasses import dataclass, field
from dataclasses import asdict
import copy
import hashlib
import os
import stat

import controller_event_witness as witness
import job_witness
import producer_provenance as producer


class CaptureDenied(Exception):
    """The pinned runner event or its local identity could not be captured."""


@dataclass(frozen=True)
class CapturedEvent:
    # An event can include PR text; keep raw bytes out of an object's repr.
    raw: bytes = field(repr=False)
    digest: str


def _require(value):
    if not value:
        raise CaptureDenied('Controller event capture denied') from None


def _snapshot(info):
    return tuple(getattr(info, name) for name in
                 ('st_dev', 'st_ino', 'st_mode', 'st_size', 'st_mtime_ns', 'st_ctime_ns'))


def _open_file(path):
    """Open every path component without following symlinks; return fd and chain."""
    _require(type(path) is str and path.startswith('/') and os.path.normpath(path) == path
             and path != '/' and all(32 <= ord(c) < 127 for c in path)
             and hasattr(os, 'O_NOFOLLOW') and hasattr(os, 'O_DIRECTORY')
             and hasattr(os, 'O_NONBLOCK'))
    parts = path.split('/')[1:]
    _require(all(part not in ('', '.', '..') for part in parts))
    directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    file_flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    directory = os.open('/', directory_flags)
    chain = []
    try:
        root = os.fstat(directory)
        chain.append((root.st_dev, root.st_ino, root.st_mode))
        for part in parts[:-1]:
            following = os.open(part, directory_flags, dir_fd=directory)
            os.close(directory)
            directory = following
            info = os.fstat(directory)
            _require(stat.S_ISDIR(info.st_mode))
            chain.append((info.st_dev, info.st_ino, info.st_mode))
        before_open = os.stat(parts[-1], dir_fd=directory, follow_symlinks=False)
        _require(stat.S_ISREG(before_open.st_mode))
        result = os.open(parts[-1], file_flags, dir_fd=directory)
        try:
            _require(_snapshot(os.fstat(result)) == _snapshot(before_open))
        except Exception:
            os.close(result)
            raise
        return result, tuple(chain)
    finally:
        os.close(directory)


def capture(policy, *, event_path, environment):
    """Capture exact bytes from a pinned runner path and verify expected context.

    ``policy`` and ``event_path`` are independently host-pinned; they must not
    be selected from the request or from the candidate. ``environment`` must
    be the controller process's runner context. The function reads no candidate
    code and has no side effects, but local variables, runner environment and
    event bytes can contain sensitive data. A protected host must not log them.
    Reopening the path and checking file metadata catches sampled changes; it
    cannot prevent concurrent/ABA changes or authenticate a malicious runner.
    The witness service must separately authenticate capture and its graph.
    """
    first = second = None
    try:
        producer._validate_policy(policy)
        original = job_witness._canonical(asdict(policy))
        pinned = copy.deepcopy(policy)
        producer._validate_policy(pinned)
        def unchanged():
            _require(job_witness._canonical(asdict(policy)) == original
                     and job_witness._canonical(asdict(pinned)) == original)
        unchanged()
        job = pinned.expected_job
        _require(job.event_name == 'workflow_run' and type(environment) is dict)
        required = {'GITHUB_EVENT_NAME': 'workflow_run', 'GITHUB_EVENT_PATH': event_path,
                    'GITHUB_REPOSITORY': job.repository, 'GITHUB_REPOSITORY_ID': str(job.repository_id),
                    'GITHUB_REF': job.ref, 'GITHUB_SHA': job.sha,
                    'GITHUB_WORKFLOW_REF': job.workflow_ref, 'GITHUB_WORKFLOW_SHA': job.workflow_sha,
                    'GITHUB_RUN_ID': str(job.run_id), 'GITHUB_RUN_ATTEMPT': str(job.run_attempt)}
        _require(all(type(environment.get(k)) is str and environment[k] == v for k, v in required.items()))
        first, chain = _open_file(event_path)
        before = os.fstat(first)
        _require(stat.S_ISREG(before.st_mode) and 0 < before.st_size <= witness.MAX_EVENT)
        output = bytearray()
        while True:
            chunk = os.read(first, min(65536, witness.MAX_EVENT + 1 - len(output)))
            if not chunk:
                break
            output.extend(chunk)
            _require(len(output) <= witness.MAX_EVENT)
        after = os.fstat(first)
        _require(len(output) == before.st_size and _snapshot(before) == _snapshot(after))
        second, chain_after = _open_file(event_path)
        _require(chain_after == chain and _snapshot(os.fstat(second)) == _snapshot(before))
        unchanged()
        raw = bytes(output)
        _require(witness._event(raw, pinned) is True)
        unchanged()
        return CapturedEvent(raw, 'sha256:' + hashlib.sha256(raw).hexdigest())
    except Exception:
        pass
    finally:
        for fd in (first, second):
            if fd is not None:
                os.close(fd)
    raise CaptureDenied('Controller event capture unavailable') from None
