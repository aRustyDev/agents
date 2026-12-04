#!/usr/bin/env python3
"""Build a deterministic, source-allowlisted Lambda fixture zip locally.

The archive includes the hard-deny handler and an alternative fixture handler;
installing or enabling the latter needs independently qualified invocation
exclusion. No AWS calls, credentials, tokens, or release keys are handled.
"""
import argparse
import base64
import hashlib
import io
import os
from pathlib import Path
import stat
import zipfile


SOURCES = (
    'infrastructure/recovery_verifier_fixture.py',
    'experimental_blob_authority.py',
    'experimental_checkpoint.py',
    'experimental_dynamodb_journal.py',
    'experimental_history_authority.py',
)
MAX_SOURCE_BYTES = 1024 * 1024


def _source_bytes(root, name):
    path = root / name
    fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0))
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > MAX_SOURCE_BYTES:
            raise ValueError('Fixture source must be a bounded regular file')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            data = stream.read(MAX_SOURCE_BYTES + 1)
        if len(data) != info.st_size or len(data) > MAX_SOURCE_BYTES:
            raise ValueError('Fixture source changed or exceeded its bound')
        return data
    finally:
        os.close(fd)


def _archive_bytes(root):
    """Pack only named source files with fixed metadata and no compression."""
    root = Path(root)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', compression=zipfile.ZIP_STORED) as archive:
        for name in SOURCES:
            data = _source_bytes(root, name)
            entry = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = (stat.S_IFREG | 0o644) << 16
            entry.compress_type = zipfile.ZIP_STORED
            entry.filename = Path(name).name
            archive.writestr(entry, data)
    return buffer.getvalue()


def build(output):
    """Create a new private artifact; never overwrite an existing file."""
    artifact = _archive_bytes(Path(__file__).resolve().parent.parent)
    path = os.fspath(output)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    try:
        with os.fdopen(fd, 'wb', closefd=False) as stream:
            stream.write(artifact)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        try:
            os.unlink(path)
        except OSError:
            pass
        raise
    finally:
        os.close(fd)
    digest = hashlib.sha256(artifact).digest()
    return digest.hex(), base64.b64encode(digest).decode('ascii')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', help='path to a new zip file; existing files are never overwritten')
    args = parser.parse_args()
    hex_digest, b64_digest = build(args.output)
    print('SHA-256 (hex):', hex_digest)
    print('Lambda CodeSha256 (base64):', b64_digest)


if __name__ == '__main__':
    main()
