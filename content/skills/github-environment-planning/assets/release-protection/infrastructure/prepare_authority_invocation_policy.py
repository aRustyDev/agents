#!/usr/bin/env python3
"""Render the exact invocation policy for one disposable authority."""
import argparse
import json
import re


def prepare(function_arn, api_id):
    match = re.fullmatch(
        r'arn:aws:lambda:([a-z]{2}-[a-z]+-[0-9]+):([0-9]{12}):function:[A-Za-z0-9_-]{1,64}',
        function_arn,
    )
    if match is None or re.fullmatch(r'[a-z0-9]{10}', api_id) is None:
        raise ValueError('Invalid fixture function ARN or REST API ID')
    region, account = match.groups()
    prefix = f'arn:aws:execute-api:{region}:{account}:{api_id}/fixture'
    routes = [
        f'{prefix}/{method}/{path}' for method, path in (
            ('POST', 'preflight'),
            ('POST', 'webhook'),
            ('GET', 'v1/status'),
            ('POST', 'v1/opt-in'),
            ('POST', 'v1/reject'),
            ('POST', 'v1/settle'),
        )
    ]
    scope = {'Action': 'lambda:InvokeFunction', 'Resource': [function_arn, f'{function_arn}:*']}
    return {'Version': '2012-10-17', 'Statement': [
        dict(scope, Sid='DenyDirectIamInvocations', Effect='Deny', Principal='*', Condition={
            'BoolIfExists': {'aws:PrincipalIsAWSService': 'false'},
        }),
        dict(scope, Sid='DenyOtherServiceInvocations', Effect='Deny', Principal='*', Condition={
            'Bool': {'aws:PrincipalIsAWSService': 'true'},
            'StringNotEquals': {'aws:PrincipalServiceName': 'apigateway.amazonaws.com'},
        }),
        dict(scope, Sid='DenyOtherGatewayRoutes', Effect='Deny',
             Principal={'Service': 'apigateway.amazonaws.com'}, Condition={
                 'ArnNotEquals': {'aws:SourceArn': routes},
             }),
        {
            'Sid': 'AllowOnlyFixtureApiRoutes',
            'Effect': 'Allow',
            'Principal': {'Service': 'apigateway.amazonaws.com'},
            'Action': 'lambda:InvokeFunction',
            'Resource': function_arn,
            'Condition': {'StringEquals': {'aws:SourceAccount': account}, 'ArnEquals': {'aws:SourceArn': routes}},
        },
    ]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--function-arn', required=True)
    parser.add_argument('--api-id', required=True)
    arguments = parser.parse_args()
    try:
        document = prepare(arguments.function_arn, arguments.api_id)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(document, indent=2))


if __name__ == '__main__':
    main()
