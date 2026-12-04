"""Protected disposable fixture bootstrap. Default handler is hard deny."""
import base64
import json
import os
import re
import subprocess
import tempfile
import time
from datetime import datetime, timezone

import experimental_aws_ingress as gateway
import experimental_dynamodb_journal as journal_provider
import experimental_repository_reservation as reservation
import experimental_request_binding as binding
import fixture_dynamo_witness
import fixture_effect_broker as broker
import fixture_lambda_settlement_verifier as verifier
import fixture_runtime_composition as composition
import fixture_witnessed_journal as witness
import graph_evidence
import policy


class BootstrapError(RuntimeError):
    pass


def _fields(value, names):
    if type(value) is not dict or set(value) != set(names.split()):
        raise BootstrapError('Invalid protected configuration')
    return value


def _roles(value):
    if type(value) is not list or len(value) != len(set(value)):
        raise BootstrapError('Invalid role pins')
    return gateway._roles(frozenset(value))


def parse_manifest(raw, region):
    """Parse exact nonsecret pins before any provider request."""
    try:
        if type(raw) is not str or not 0 < len(raw.encode('utf-8')) <= 16000:
            raise ValueError('manifest')
        obj = json.loads(raw, object_pairs_hook=gateway._unique,
                         parse_constant=lambda _: (_ for _ in ()).throw(ValueError('constant')))
        names = 'region runtime_function_arn gateway repository policy graph apps journal witness credentials verifier report roles forbidden_app_ids'
        fault_key = 'drop_opt_in_response_for_operation'
        selected_fault = type(obj) is dict and fault_key in obj
        _fields(obj, names + (' ' + fault_key if selected_fault else ''))
        fault_operation = obj.get(fault_key)
        if selected_fault and not reservation._request_id(fault_operation):
            raise ValueError('invalid qualification operation')
        if gateway._json(obj) != raw or obj['region'] != region:
            raise ValueError('manifest format')
        g = _fields(obj['gateway'], 'api_id account_id stage')
        r = _fields(obj['repository'], 'repository_id owner name environment variable')
        p = _fields(obj['policy'], 'installation_id default_branch environment_id workflow_id operation')
        gr = _fields(obj['graph'], 'workflow_path event audience preflight_job_name reviewed_sha256 expected_job_names')
        j = _fields(obj['journal'], 'table_arn table_id incarnation')
        w = _fields(obj['witness'], 'table_arn table_id')
        c = _fields(obj['credentials'], 'secret_arn version_id')
        v = _fields(obj['verifier'], 'function_arn')
        report = _fields(obj['report'], 'bucket key_prefix owner_account_id region min_retention_seconds')
        roles = _fields(obj['roles'], 'readers reservers recovery operators intake')
        readers, reservers, recovery, operators = (_roles(roles[k]) for k in ('readers', 'reservers', 'recovery', 'operators'))
        if (not reservers <= readers or not recovery <= readers or recovery & reservers or not operators <= reservers
                or type(roles['intake']) is not str or roles['intake'] not in reservers):
            raise ValueError('roles')
        repo = binding._repository(binding.Repository(**r))
        if type(obj['apps']) is not list or len(obj['apps']) != 4:
            raise ValueError('apps')
        apps = tuple(broker.App(**_fields(a, 'app_id installation_id role')) for a in obj['apps'])
        forbidden = obj['forbidden_app_ids']
        if (type(forbidden) is not list or not forbidden or any(not broker._positive(x) for x in forbidden)
                or len(set(forbidden)) != len(forbidden) or any(a.app_id in forbidden for a in apps)
                or {a.role for a in apps} != broker._GRANTS.keys() or len({a.app_id for a in apps}) != 4
                or len({a.installation_id for a in apps}) != 4
                or any(not broker._positive(a.app_id) or not broker._positive(a.installation_id) for a in apps)):
            raise ValueError('disposable Apps')
        if (type(gr['reviewed_sha256']) is not list or type(gr['expected_job_names']) is not list
                or gr['event'] != 'push'):
            raise ValueError('graph')
        ref = 'refs/heads/' + p['default_branch']
        pc = policy.Config(repo.owner, repo.name, repo.repository_id, p['installation_id'], p['default_branch'],
            repo.environment, p['environment_id'], repo.variable,
            (policy.WorkflowRule(p['workflow_id'], gr['workflow_path'], gr['event'], p['operation']),))
        graph = graph_evidence.GraphConfig(repo.repository_id, p['workflow_id'],
            f'{repo.owner}/{repo.name}/{gr["workflow_path"]}@{ref}', gr['workflow_path'], ref, gr['event'],
            gr['audience'], gr['preflight_job_name'], tuple(gr['reviewed_sha256']), tuple(gr['expected_job_names']))
        policy._valid_config(pc)
        composition._validate_graph(graph)
        if not any(a.role == 'policy' and a.installation_id == p['installation_id'] for a in apps):
            raise ValueError('policy App')
        config_gateway = gateway._config(gateway.IngressConfig(g['api_id'], g['account_id'], g['stage'], readers))
        if (type(obj['runtime_function_arn']) is not str or not re.fullmatch(
                rf'arn:aws:lambda:{re.escape(region)}:{g["account_id"]}:function:[A-Za-z0-9_-]{{1,64}}(?::[A-Za-z0-9_-]{{1,128}})?',
                obj['runtime_function_arn'])):
            raise ValueError('runtime function identity')
        domain = reservation.domain_for_origin(pc.api_origin)
        pins = witness.Pins(f'{domain}:{repo.repository_id}', j['incarnation'],
                            f'{j["table_arn"]}#{j["table_id"]}', f'{w["table_arn"]}#{w["table_id"]}')
        if (type(c['secret_arn']) is not str or not re.fullmatch(
                rf'arn:aws:secretsmanager:{re.escape(region)}:{g["account_id"]}:secret:[A-Za-z0-9/_+=.@-]+', c['secret_arn'])
                or type(c['version_id']) is not str or not re.fullmatch(r'[A-Za-z0-9-]{32,64}', c['version_id'])
                or type(v['function_arn']) is not str or not v['function_arn'].startswith(f'arn:aws:lambda:{region}:')):
            raise ValueError('provider pins')
        config = composition.FixtureConfig(config_gateway, repo, pc, graph, apps, j['table_arn'], j['table_id'],
            region, j['incarnation'], pins, readers, reservers, recovery, operators, roles['intake'])
        if (type(report['bucket']) is not str or not re.fullmatch(r'[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]', report['bucket'])
                or type(report['key_prefix']) is not str or not re.fullmatch(r'[A-Za-z0-9_./-]{1,512}', report['key_prefix'])
                or type(report['owner_account_id']) is not str or not re.fullmatch(r'[0-9]{12}', report['owner_account_id'])
                or report['owner_account_id'] == g['account_id']
                or type(report['region']) is not str or not re.fullmatch(r'[a-z]{2}(?:-gov)?-[a-z]+-[0-9]+', report['region'])
                or type(report['min_retention_seconds']) is not int or report['min_retention_seconds'] < 1):
            raise ValueError('report pins')
        return config, w, c, v, report, fault_operation
    except Exception:
        raise BootstrapError('Invalid protected manifest') from None


def _secret(client, pin, apps):
    response = client.get_secret_value(SecretId=pin['secret_arn'], VersionId=pin['version_id'])
    meta = response.get('ResponseMetadata')
    if (response.get('ARN') != pin['secret_arn'] or response.get('VersionId') != pin['version_id']
            or type(meta) is not dict or type(meta.get('HTTPStatusCode')) is not int or meta['HTTPStatusCode'] != 200
            or type(meta.get('RetryAttempts')) is not int or meta['RetryAttempts'] != 0
            or type(response.get('SecretString')) is not str or len(response['SecretString']) > 50000):
        raise BootstrapError('Credential version unavailable')
    value = json.loads(response['SecretString'], object_pairs_hook=gateway._unique)
    _fields(value, 'apps webhook_secret')
    if type(value['apps']) is not dict or set(value['apps']) != broker._GRANTS.keys():
        raise BootstrapError('Invalid credential roles')
    keys = {}
    for app in apps:
        item = _fields(value['apps'][app.role], 'app_id private_key_pem')
        pem = item['private_key_pem']
        if (type(item['app_id']) is not int or item['app_id'] != app.app_id or type(pem) is not str
                or not re.fullmatch(r'-----BEGIN (?P<label>RSA PRIVATE KEY|PRIVATE KEY)-----\n[A-Za-z0-9+/=\n]+-----END (?P=label)-----\n?', pem)):
            raise BootstrapError('Invalid fixture credential')
        _check_rsa_key(pem.encode('ascii'))
        keys[app.role] = pem.encode('ascii')
    if len(set(keys.values())) != len(apps):
        raise BootstrapError('Fixture App keys must be distinct')
    secret = value['webhook_secret']
    if type(secret) is not str or not re.fullmatch(r'[!-~]{32,1024}', secret):
        raise BootstrapError('Invalid webhook secret')
    return keys, secret.encode('ascii')


def _check_rsa_key(key):
    """Check RSA integrity with fixed OpenSSL without exporting private material."""
    path = None
    try:
        fd, path = tempfile.mkstemp(prefix='fixture-key-check-', dir='/tmp')
        with os.fdopen(fd, 'wb') as stream:
            stream.write(key)
        subprocess.run(['/usr/bin/openssl', 'rsa', '-in', path, '-check', '-noout'],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10, check=True)
    except Exception:
        raise BootstrapError('Fixture RSA key unavailable') from None
    finally:
        if path is not None:
            os.unlink(path)


def _app_jwt(app, keys):
    now = int(time.time())
    enc = lambda value: base64.urlsafe_b64encode(value).rstrip(b'=')
    data = enc(b'{"alg":"RS256","typ":"JWT"}') + b'.' + enc(json.dumps(
        {'iat': now - 60, 'exp': now + 540, 'iss': str(app.app_id)}, separators=(',', ':')).encode('ascii'))
    path = None
    try:
        fd, path = tempfile.mkstemp(prefix='fixture-app-key-', dir='/tmp')
        with os.fdopen(fd, 'wb') as stream:
            stream.write(keys[app.role])
        signature = subprocess.run(['/usr/bin/openssl', 'dgst', '-sha256', '-sign', path], input=data,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10, check=True).stdout
        if not signature:
            raise ValueError('empty signature')
        return (data + b'.' + enc(signature)).decode('ascii')
    except Exception:
        raise BootstrapError('Fixture App signing unavailable') from None
    finally:
        if path is not None:
            os.unlink(path)


def build_fixture_handler(manifest, region, *, client_factory, confirm_retained=None):
    """Build only from protected config and a qualified report checker."""
    try:
        if not callable(client_factory) or (confirm_retained is not None and not callable(confirm_retained)):
            raise BootstrapError('Missing provider')
        config, witness_cfg, secret_cfg, verifier_cfg, report, fault_operation = parse_manifest(manifest, region)
        dynamo = client_factory('dynamodb', region)
        secrets = client_factory('secretsmanager', region)
        lambdas = client_factory('lambda', region)
        s3 = client_factory('s3', report['region'])
        for client in (dynamo, secrets, lambdas, s3):
            retries = client.meta.config.retries
            if (type(retries) is not dict or type(retries.get('total_max_attempts')) is not int
                    or retries['total_max_attempts'] != 1 or 'max_attempts' in retries):
                raise BootstrapError('SDK retries enabled')
        journal_provider.DynamoJournal(dynamo, table_arn=config.table_arn, table_id=config.table_id,
            region=region, incarnation=config.incarnation,
            domain=reservation.domain_for_origin(config.policy.api_origin), repository_id=config.repository.repository_id)
        adapter = fixture_dynamo_witness.DynamoWitness(dynamo, table_arn=witness_cfg['table_arn'],
            table_id=witness_cfg['table_id'], region=region, pins=config.witness_pins)
        if confirm_retained is None:
            from fixture_s3_retained_report import S3RetainedReportReader
            reader = S3RetainedReportReader(s3, bucket=report['bucket'], key_prefix=report['key_prefix'],
                owner_account_id=report['owner_account_id'], runtime_account_id=config.gateway.account_id,
                clock=lambda: datetime.now(timezone.utc), min_retention_seconds=report['min_retention_seconds'])
            confirm_retained = reader.confirm_retained
        settlement = verifier.LambdaSettlementVerifier(lambdas, function_arn=verifier_cfg['function_arn'],
            runtime_account_id=config.gateway.account_id, confirm_retained=confirm_retained)
        keys, webhook = _secret(secrets, secret_cfg, config.apps)
        dependencies = composition.FixtureDependencies(
            dynamo, adapter, settlement, lambda app: _app_jwt(app, keys), webhook,
            drop_opt_in_response_for_operation=fault_operation)
        return composition.make_handler(config, dependencies)
    except Exception:
        raise BootstrapError('Fixture runtime unavailable') from None


def client_factory(service, region):
    import boto3
    from botocore.config import Config
    return boto3.client(service, region_name=region, config=Config(retries={'total_max_attempts': 1},
                                                                 connect_timeout=5, read_timeout=15))


def fixture_lambda_handler(event, context):
    try:
        manifest, region = os.environ['ISSUE868_FIXTURE_MANIFEST'], os.environ['AWS_REGION']
        parse_manifest(manifest, region)
        expected = json.loads(manifest)['runtime_function_arn']
        if type(getattr(context, 'invoked_function_arn', None)) is not str or context.invoked_function_arn != expected:
            raise BootstrapError('Runtime Lambda identity differs')
        handler = build_fixture_handler(manifest, region,
                                        client_factory=client_factory)
        return handler(event, context)
    except Exception:
        return gateway._response(503, '{"error":"operation unavailable"}')


def lambda_handler(event, context):
    return gateway._response(503, '{"error":"operation unavailable"}')
