"""Read-only synthetic fixture handler. Never connect to a real journal."""
import json
import os
import experimental_dynamodb_journal as dynamo
import experimental_history_authority as history
import experimental_blob_authority as blob


def handler(event, context):
    try:
        path = event['path']
        if (event['httpMethod'] != 'GET' or path not in ('/v1/head', '/v1/history')
                or event.get('body') not in (None, '') or event.get('queryStringParameters') not in (None, {})):
            raise ValueError('invalid request')
        env = os.environ
        client = dynamo.make_client(env['AWS_REGION'])
        journal = dynamo.DynamoJournal(client, table_arn=env['TABLE_ARN'], table_id=env['TABLE_ID'],
                                      region=env['AWS_REGION'], incarnation='4'*64, domain='1'*64,
                                      repository_id=868)
        authority = history.HistoryAuthority(journal, '1'*64, repository_id=868)
        _, records, recoveries, _ = authority._history()
        if path == '/v1/head':
            result = {'record': json.loads(blob._encode(records[-1]))}
        else:
            result = {'entries': [{'record': json.loads(blob._encode(r)), 'recovery': v}
                                  for r, v in zip(records, recoveries)]}
        return {'statusCode': 200, 'headers': {'Content-Type': 'application/json', 'Cache-Control': 'no-store'},
                'body': json.dumps(result, sort_keys=True, separators=(',', ':'), ensure_ascii=True)}
    except Exception:
        return {'statusCode': 503, 'body': '{"error":"unavailable"}'}
