#!/usr/bin/env python3
"""Prepare exact single-partition reservation enrollment files; never call AWS."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import experimental_repository_reservation as reservation
import prepare_fixture_enrollment as fixture


def prepare(*, origin, table_arn, table_id, region, incarnation, repository_id,
            runtime_role, initializer_role, installed_policy):
    """Reuse strict baseline policy validation and replace the journal genesis."""
    domain = reservation.domain_for_origin(origin)
    temporary, transaction, identity, probe = fixture.prepare(
        table_arn=table_arn, table_id=table_id, region=region, incarnation=incarnation,
        domain=domain, repository_id=repository_id, snapshot_digest='0' * 64,
        runtime_role=runtime_role, initializer_role=initializer_role, installed_policy=installed_policy)
    genesis = reservation.genesis_entry(origin, repository_id, incarnation)
    transaction['TransactItems'][1]['Put']['Item']['data']['B'] = base64.b64encode(genesis).decode('ascii')
    return temporary, transaction, identity, probe


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ('origin', 'table-arn', 'table-id', 'region', 'incarnation', 'runtime-role',
                 'initializer-role', 'installed-policy', 'output-directory'):
        parser.add_argument('--' + flag, required=True)
    parser.add_argument('--repository-id', required=True, type=int)
    args = parser.parse_args()
    original = json.loads(Path(args.installed_policy).read_text())
    temporary, transaction, identity, probe = prepare(origin=args.origin, table_arn=args.table_arn,
        table_id=args.table_id, region=args.region, incarnation=args.incarnation,
        repository_id=args.repository_id, runtime_role=args.runtime_role,
        initializer_role=args.initializer_role, installed_policy=original)
    out = Path(args.output_directory)
    out.mkdir(mode=0o700)
    values = {'original-policy.json': original, 'temporary-policy.json': temporary,
              'genesis-transaction.json': transaction, 'initializer-identity-policy.json': identity,
              'denied-probe-transaction.json': probe}
    hashes = {}
    for name, value in values.items():
        encoded = (json.dumps(value, sort_keys=True, separators=(',', ':')) + '\n').encode('ascii')
        fd = os.open(out / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o600)
        with os.fdopen(fd, 'wb') as stream:
            stream.write(encoded)
        hashes[name] = hashlib.sha256(encoded).hexdigest()
    print(json.dumps({'files': hashes, 'status': 'prepared-only; no AWS action performed'}, sort_keys=True))


if __name__ == '__main__':
    main()
