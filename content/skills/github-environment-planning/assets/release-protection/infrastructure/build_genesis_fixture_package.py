#!/usr/bin/env python3
"""Build the separate synthetic initializer zip; no network or credentials."""
import argparse

import build_fixture_package as package


# This list is separate from the ingress fixture and contains no release key.
GENESIS_SOURCES = (
    'experimental_fixture_genesis_initializer.py',
    'experimental_fixed_genesis_service.py',
    'experimental_dynamodb_journal.py',
    'experimental_history_authority.py',
    'experimental_checkpoint.py',
    'experimental_blob_authority.py',
)


def build(output):
    previous = package.SOURCES
    try:
        package.SOURCES = GENESIS_SOURCES
        return package.build(output)
    finally:
        package.SOURCES = previous


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', help='new private zip path; existing files are never overwritten')
    args = parser.parse_args()
    digest, lambda_digest = build(args.output)
    print('SHA-256 (hex):', digest)
    print('Lambda CodeSha256 (base64):', lambda_digest)


if __name__ == '__main__':
    main()
