#!/usr/bin/env python3
"""Build a deterministic source-allowlisted fixture runtime Lambda zip."""
import argparse
import base64
import hashlib
import io
import os
from pathlib import Path
import stat
import zipfile

from build_fixture_package import _source_bytes

SOURCES = tuple(name + '.py' for name in (
    'app_host', 'experimental_aws_ingress', 'experimental_blob_authority', 'experimental_checkpoint',
    'experimental_checkpoint_lock', 'experimental_dynamodb_journal', 'experimental_history_authority',
    'experimental_journal_service', 'experimental_repository_reservation', 'experimental_request_binding',
    'fixture_dynamo_witness', 'fixture_effect_broker', 'fixture_effect_journal',
    'fixture_lambda_settlement_verifier', 'fixture_opt_in_writer', 'fixture_pending_observer',
    'fixture_release_intake', 'fixture_runtime', 'fixture_runtime_aws_bootstrap', 'fixture_runtime_composition',
    'fixture_runtime_ingress', 'fixture_s3_retained_report', 'fixture_witnessed_journal',
    'graph_evidence', 'graph_github', 'inbox_transitions', 'oidc_validator',
    'policy', 'shared_fixture_journal', 'writer_sequencer',
))


def archive(root):
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_STORED) as z:
        for name in SOURCES:
            item = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            item.create_system = 3
            item.external_attr = (stat.S_IFREG | 0o644) << 16
            item.compress_type = zipfile.ZIP_STORED
            z.writestr(item, _source_bytes(Path(root), name))
    return output.getvalue()


def build(path):
    data = archive(Path(__file__).resolve().parent.parent)
    fd = os.open(os.fspath(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    try:
        with os.fdopen(fd, 'wb', closefd=False) as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        os.unlink(path)
        raise
    finally:
        os.close(fd)
    digest = hashlib.sha256(data).digest()
    return digest.hex(), base64.b64encode(digest).decode('ascii')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output')
    digest, lambda_digest = build(parser.parse_args().output)
    print('SHA-256 (hex):', digest)
    print('Lambda CodeSha256 (base64):', lambda_digest)


if __name__ == '__main__':
    main()
