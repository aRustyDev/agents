"""Read-only, independently authenticated observation of a disposable fixture.

Never use this as a release, recovery, provenance or anti-rollback verifier.
The caller must independently pin the account, reader role ID and table identity,
and protect the credentials, endpoint, code, configuration and every writer.
A scan is not a transactional snapshot; a concurrent writer can change data
between or during reads, and table identity checks do not prevent replacement.
"""
import argparse
import hashlib
import json
import re


class VerificationError(RuntimeError):
    """The synthetic observation is missing, changed, or uncertain."""


def _response(response):
    metadata = response.get('ResponseMetadata') if type(response) is dict else None
    if (type(metadata) is not dict or type(metadata.get('HTTPStatusCode')) is not int
            or metadata['HTTPStatusCode'] != 200 or type(metadata.get('RetryAttempts')) is not int
            or metadata['RetryAttempts'] != 0):
        raise VerificationError('Uncertain AWS response')
    return response


def _expected(table_arn, table_id):
    identity = json.dumps([table_arn, table_id, 'b' * 64, 'a' * 64, 1],
                          separators=(',', ':'), ensure_ascii=True).encode('ascii')
    partition = 'issue-868#' + hashlib.sha256(b'issue-868/dynamo/v1\0' + identity).hexdigest()
    record = json.dumps({'version': 2, 'domain': 'a' * 64, 'generation': 0,
                         'phase': 'settled', 'digest': 'c' * 64, 'operation': None,
                         'target': None}, sort_keys=True, separators=(',', ':'))
    entry = json.dumps({'version': 2, 'sequence': 0, 'previous': '0' * 64,
                        'record': record, 'recovery': None}, sort_keys=True,
                       separators=(',', ':')).encode('ascii')
    def key(sort):
        return {'pk': {'S': partition}, 'sk': {'S': sort}}
    return [dict(key('head'), revision={'N': '1'}),
            dict(key('entry#00000000000000000000'), data={'B': entry})]


def verify(sts, client, *, account, reader_role_id, initializer_role_id, table_arn, table_id, region):
    """Make an independent, strongly consistent read of one synthetic table.

    Both clients must be authenticated and configured for verified regional TLS
    with retries disabled. This checks a single current observation only.
    """
    try:
        if (type(account) is not str or not re.fullmatch(r'[0-9]{12}', account)
                or type(reader_role_id) is not str or not re.fullmatch(r'AROA[A-Z0-9]{12,}', reader_role_id)
                or type(initializer_role_id) is not str or not re.fullmatch(r'AROA[A-Z0-9]{12,}', initializer_role_id)
                or reader_role_id == initializer_role_id
                or type(region) is not str or not re.fullmatch(r'[a-z]{2}(?:-gov)?-[a-z]+-[0-9]+', region)
                or type(table_arn) is not str
                or not re.fullmatch(rf'arn:aws:dynamodb:{re.escape(region)}:{account}:table/issue-868-[A-Za-z0-9_.-]+', table_arn)
                or type(table_id) is not str or not re.fullmatch(r'[a-f0-9-]{36}', table_id)):
            raise ValueError('Invalid fixture identity')
        identity = _response(sts.get_caller_identity())
        if identity.get('Account') != account or not str(identity.get('UserId', '')).startswith(reader_role_id + ':'):
            raise ValueError('Unexpected reader identity')

        def table():
            value = _response(client.describe_table(TableName=table_arn))['Table']
            if (value.get('TableArn') != table_arn or value.get('TableId') != table_id
                    or value.get('TableStatus') != 'ACTIVE' or value.get('Replicas')
                    or value.get('GlobalTableVersion')
                    or value.get('KeySchema') != [{'AttributeName': 'pk', 'KeyType': 'HASH'},
                                                  {'AttributeName': 'sk', 'KeyType': 'RANGE'}]
                    or sorted((x['AttributeName'], x['AttributeType']) for x in value['AttributeDefinitions'])
                       != [('pk', 'S'), ('sk', 'S')]):
                raise ValueError('Unexpected table identity or schema')

        table()
        expected = _expected(table_arn, table_id)
        keys = [{k: item[k] for k in ('pk', 'sk')} for item in expected]
        pair = _response(client.transact_get_items(TransactItems=[
            {'Get': {'TableName': table_arn, 'Key': key}} for key in keys]))
        if pair.get('Responses') != [{'Item': item} for item in expected]:
            raise ValueError('Genesis pair differs')

        rows, cursor = [], None
        while True:
            kwargs = {'TableName': table_arn, 'ConsistentRead': True, 'Limit': 3}
            if cursor is not None:
                kwargs['ExclusiveStartKey'] = cursor
            page = _response(client.scan(**kwargs))
            items = page.get('Items')
            if type(items) is not list or len(items) > 3:
                raise ValueError('Invalid scan page')
            rows.extend(items)
            if len(rows) > 2:
                raise ValueError('Unexpected rows')
            next_cursor = page.get('LastEvaluatedKey')
            if not next_cursor:
                break
            if (not items or type(next_cursor) is not dict or next_cursor != {k: items[-1].get(k) for k in ('pk', 'sk')}
                    or next_cursor == cursor):
                raise ValueError('Invalid scan cursor')
            cursor = next_cursor
        if len(rows) != 2 or any(rows.count(item) != 1 for item in expected):
            raise ValueError('Unexpected table contents')
        table()
        return True
    except Exception:
        raise VerificationError('Synthetic observation unavailable or unqualified') from None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('account', 'reader-role-id', 'initializer-role-id', 'table-arn', 'table-id', 'region'):
        parser.add_argument('--' + arg, required=True)
    args = parser.parse_args()
    import boto3
    from botocore.config import Config
    config = Config(retries={'mode': 'standard', 'total_max_attempts': 1}, connect_timeout=5, read_timeout=10)
    session = boto3.Session(region_name=args.region)
    sts = session.client('sts', endpoint_url=f'https://sts.{args.region}.amazonaws.com', verify=True, config=config)
    dynamo = session.client('dynamodb', endpoint_url=f'https://dynamodb.{args.region}.amazonaws.com', verify=True, config=config)
    verify(sts, dynamo, account=args.account, reader_role_id=args.reader_role_id, initializer_role_id=args.initializer_role_id,
           table_arn=args.table_arn, table_id=args.table_id, region=args.region)
    print('synthetic-genesis-independently-observed; provenance and quiescence unproven')


if __name__ == '__main__':
    main()
