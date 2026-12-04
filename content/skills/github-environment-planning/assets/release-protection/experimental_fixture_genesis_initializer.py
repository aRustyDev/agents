"""Synthetic-only fixed-genesis Lambda fixture. Not an admission authority.

There is no caller-supplied transaction, target or release data. A trusted
administrator must independently protect code, configuration, the role, table,
invocation permissions and every alternate writer. This code does not prove
that protection or prevent administrative rollback. Deploy disabled and invoke
only synchronously, with no automatic invocation, SDK or proxy retries. A lost
response is ambiguous; do not retry or infer history from the current read.

The public client-context marker is a fixture-only synchronous-invocation gate,
not a secret or caller authentication. It relies on Lambda supplying the real
context object and not passing ClientContext on asynchronous Invoke calls.
It does not cancel in-flight synchronous calls or prove the queue is drained.
"""
import os

import experimental_dynamodb_journal as dynamo
import experimental_fixed_genesis_service as genesis

# Deliberately synthetic constants: never substitute a real repository or snapshot.
_DOMAIN = 'a' * 64
_INCARNATION = 'b' * 64
_SNAPSHOT = 'c' * 64
_REPOSITORY = 1
_CLIENT_CONTEXT = {'purpose': 'issue-868-fixture-synchronous-v1'}


def handler(event, context):
    """Submit one code-constructed transaction and confirm current fixture state."""
    try:
        client_context = getattr(context, 'client_context', None)
        marker = getattr(client_context, 'custom', None)
    except Exception:
        raise RuntimeError('Fixture request denied') from None
    if (type(event) is not dict or event or type(marker) is not dict
            or marker != _CLIENT_CONTEXT
            or os.environ.get('FIXTURE_INITIALIZATION_ENABLED') != 'true'):
        raise RuntimeError('Fixture request denied')
    try:
        pins = genesis.GenesisPins(
            os.environ['FIXTURE_TABLE_ARN'], os.environ['FIXTURE_TABLE_ID'],
            os.environ['AWS_REGION'], _INCARNATION, _DOMAIN, _REPOSITORY, _SNAPSHOT)
        client = dynamo.make_client(pins.region)
        service = genesis.FixedGenesisService(pins, client)
        service._journal._check_table()
        response = client.transact_write_items(**service.request_for_review())
        metadata = response.get('ResponseMetadata') if type(response) is dict else None
        if (type(metadata) is not dict
                or type(metadata.get('HTTPStatusCode')) is not int
                or metadata['HTTPStatusCode'] != 200
                or type(metadata.get('RetryAttempts')) is not int
                or metadata['RetryAttempts'] != 0):
            raise ValueError('Uncertain transaction response')
        if service.observe_exact_genesis() is not True:
            raise ValueError('Fixture confirmation failed')
    except Exception:
        raise RuntimeError('Fixture enrollment outcome unavailable or unqualified') from None
    return {'result': 'synthetic-genesis-observed'}
