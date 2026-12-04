"""Managed Lambda entrypoints for an independently operated verifier."""
import base64
import hashlib
import json
import os
import re
from datetime import datetime, timezone

import fixture_independent_settlement_provider as provider


def handler(event, context):
    """Default handler is deliberately disabled."""
    raise RuntimeError('Independent verifier is disabled')


def enabled_handler(event, context):
    """Return base64 receipt text; managed Lambda serializes it as a JSON string."""
    try:
        encoded = os.environ['SETTLEMENT_PROVIDER_MANIFEST_BASE64']
        raw = base64.b64decode(encoded, validate=True)
        if (not 0 < len(raw) <= 16384 or base64.b64encode(raw).decode('ascii') != encoded
                or hashlib.sha256(raw).hexdigest() != os.environ['SETTLEMENT_PROVIDER_MANIFEST_SHA256']):
            raise ValueError('invalid manifest')
        manifest = provider._parse(raw)
        keys = {'version', 'function_arn', 'region', 'bucket', 'owner', 'approval_prefix', 'report_prefix', 'repository_id', 'recovery_role', 'retention_seconds'}
        executing_version = os.environ.get('AWS_LAMBDA_FUNCTION_VERSION')
        if (type(manifest) is not dict or set(manifest) != keys or type(manifest['version']) is not int or manifest['version'] != 1
                or type(manifest['region']) is not str or not re.fullmatch(r'[a-z]{2}(?:-gov)?-[a-z]+-[0-9]+', manifest['region'])
                or type(manifest['function_arn']) is not str
                or not re.fullmatch(r'arn:aws:lambda:' + re.escape(manifest['region']) + r':[0-9]{12}:function:[A-Za-z0-9_-]{1,64}', manifest['function_arn'])
                or type(executing_version) is not str or not re.fullmatch(r'[1-9][0-9]{0,18}', executing_version)
                or getattr(context, 'invoked_function_arn', None) != manifest['function_arn'] + ':' + executing_version
                or os.environ.get('AWS_REGION') != manifest['region']):
            raise ValueError('invalid invocation')
        import boto3
        from botocore.config import Config
        client = boto3.client('s3', region_name=manifest['region'], config=Config(retries={'total_max_attempts': 1, 'mode': 'standard'}))
        instance = provider.IndependentSettlementProvider(client, bucket=manifest['bucket'], owner=manifest['owner'],
            approval_prefix=manifest['approval_prefix'], report_prefix=manifest['report_prefix'],
            repository_id=manifest['repository_id'], recovery_role=manifest['recovery_role'],
            retention_seconds=manifest['retention_seconds'], clock=lambda: datetime.now(timezone.utc))
        return base64.b64encode(instance.verify(event)).decode('ascii')
    except Exception:
        raise RuntimeError('Independent verification unavailable') from None
