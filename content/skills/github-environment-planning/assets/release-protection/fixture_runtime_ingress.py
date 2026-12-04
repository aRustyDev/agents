"""Private fixture runtime REST ingress; deployment and trusted wiring are external."""
import base64
import binascii
import hashlib
import json
import re

import experimental_aws_ingress as gateway
import experimental_repository_reservation as reservations
import fixture_runtime
import inbox_transitions as inbox


class RuntimeIngress:
    def __init__(self, config, runtime):
        self.config = gateway._config(config)
        if type(runtime) is not fixture_runtime.FixtureRuntime:
            raise gateway.IngressError('Invalid runtime')
        self._runtime = runtime

    def _route(self, event):
        if type(event) is not dict or type(event.get('isBase64Encoded')) is not bool:
            raise gateway.IngressError('Invalid event')
        method, path = event.get('httpMethod'), event.get('path')
        if (type(method) is not str or type(path) is not str or (method, path) not in {
                ('POST', '/preflight'), ('POST', '/webhook'), ('GET', '/v1/status'),
                ('POST', '/v1/opt-in'), ('POST', '/v1/reject'), ('POST', '/v1/settle')}):
            raise gateway.IngressError('Invalid route')
        ctx = event.get('requestContext')
        if (type(ctx) is not dict or event.get('resource') != path or ctx.get('resourcePath') != path
                or ctx.get('httpMethod') != method or ctx.get('path') != f'/{self.config.stage}{path}'
                or ctx.get('apiId') != self.config.api_id or ctx.get('stage') != self.config.stage
                or ctx.get('accountId') != self.config.account_id):
            raise gateway.IngressError('Invalid gateway context')
        for key in ('pathParameters', 'queryStringParameters', 'multiValueQueryStringParameters'):
            value = event.get(key)
            if value is not None and (type(value) is not dict or value):
                raise gateway.IngressError('Unexpected parameters')
        return method, path

    def _principal(self, event):
        # Reuse the existing stable role ID and STS session matching semantics.
        ctx = dict(event['requestContext'], httpMethod='GET', resourcePath='/v1/head',
                   path=f'/{self.config.stage}/v1/head')
        proxy = dict(event, httpMethod='GET', path='/v1/head', resource='/v1/head',
                     body=None, isBase64Encoded=False, requestContext=ctx)
        _, role = gateway.GatewayIngress._request(self, proxy)
        return reservations.Principal(role)

    @staticmethod
    def _body(event, limit, *, empty=False):
        body = event.get('body')
        if empty and body in (None, '') and (body is None or type(body) is str):
            return b''
        if type(body) is not str or len(body) > ((limit + 2) // 3) * 4 + 4:
            raise gateway.IngressError('Invalid body')
        try:
            raw = base64.b64decode(body, validate=True) if event['isBase64Encoded'] else body.encode('utf-8')
        except (ValueError, binascii.Error, UnicodeError):
            raise gateway.IngressError('Invalid body') from None
        if not 0 < len(raw) <= limit:
            raise gateway.IngressError('Invalid body size')
        return raw

    @staticmethod
    def _headers(event):
        def collect(source, multi):
            if source is None:
                return {}
            if type(source) is not dict:
                raise gateway.IngressError('Invalid headers')
            result = {}
            for name, value in source.items():
                if type(name) is not str or name.lower() in result:
                    raise gateway.IngressError('Ambiguous headers')
                if multi:
                    if type(value) is not list or len(value) != 1:
                        raise gateway.IngressError('Ambiguous header value')
                    value = value[0]
                if type(value) is not str or len(value) > 1024:
                    raise gateway.IngressError('Invalid header value')
                result[name.lower()] = value
            return result
        single = collect(event.get('headers'), False)
        multi = collect(event.get('multiValueHeaders'), True)
        if any(single[name] != value for name, value in multi.items() if name in single):
            raise gateway.IngressError('Conflicting header values')
        combined = dict(single, **multi)
        return tuple(combined[key] for key in ('x-github-delivery', 'x-hub-signature-256', 'x-github-event'))

    @staticmethod
    def _json_body(event):
        raw = RuntimeIngress._body(event, 4096)
        value = json.loads(raw.decode('utf-8'), object_pairs_hook=gateway._unique,
                           parse_constant=lambda _: (_ for _ in ()).throw(ValueError('constant')))
        if type(value) is not dict or gateway._json(value).encode('ascii') != raw:
            raise gateway.IngressError('Invalid JSON body')
        return value

    def handle(self, event):
        try:
            method, path = self._route(event)
            if path == '/preflight':
                raw = self._body(event, 32768)
                token = raw.decode('utf-8')
                if not re.fullmatch(r'[!-~]+', token):
                    raise gateway.IngressError('Invalid OIDC token')
                operation = 'oidc_' + hashlib.sha256(raw).hexdigest()
                self._runtime.intake.preflight(token, operation)
            elif path == '/webhook':
                raw = self._body(event, 1024 * 1024)
                delivery, signature, event_type = self._headers(event)
                self._runtime.intake.webhook(delivery, raw, signature, event_type)
            else:
                principal = self._principal(event)
                if path == '/v1/status':
                    self._body(event, 1, empty=True)
                    journal = self._runtime._journal
                    journal._authorize(principal, journal._readers)
                    revision, events, reservation, slot, projection, _, unresolved = journal._shared_state()
                    raw = journal._genesis if not events else reservations._json(events[-1]).encode('ascii')
                    detail = None
                    if reservation is not None:
                        if slot not in ('release', 'writer'):
                            raise gateway.IngressError('Invalid reservation slot')
                        detail = {'operation_id': reservation['request_id'],
                                  'generation': reservation['expected_revision'], 'slot': slot, 'run': None}
                        if slot == 'release':
                            run = next((r for r in projection.runs if r.key == projection.active), None)
                            if run is None:
                                raise gateway.IngressError('Missing reserved run')
                            detail['run'] = {'run_id': run.key.run_id, 'attempt': run.key.attempt,
                                             'delivery_ids': [item.delivery_id for item in run.webhooks]}
                    body = gateway._json({'revision': revision,
                        'head': hashlib.sha256(raw).hexdigest(), 'held': reservation is not None,
                        'unresolved': unresolved is not None, 'reservation': detail})
                    # The underlying journal limits complete histories to at most
                    # 100,000 entries; reject rather than truncate if exceeded.
                    if len(body.encode('ascii')) > 4 * 1024 * 1024:
                        raise gateway.IngressError('Status exceeds bound')
                    return gateway._response(200, body)
                value = self._json_body(event)
                if path == '/v1/opt-in':
                    if (set(value) != {'request_id', 'expected_revision', 'enabled'}
                            or not reservations._request_id(value['request_id'])
                            or type(value['expected_revision']) is not int or value['expected_revision'] < 1
                            or type(value['enabled']) is not bool):
                        raise gateway.IngressError('Invalid opt-in request')
                    self._runtime.set_opt_in(principal, reservations.ReserveRequest(value['request_id'],
                                                 value['expected_revision']), value['enabled'])
                elif path == '/v1/reject':
                    if (set(value) != {'operation_id', 'delivery_id'}
                            or not reservations._request_id(value['operation_id'])
                            or type(value['delivery_id']) is not str
                            or not re.fullmatch(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}', value['delivery_id'])):
                        raise gateway.IngressError('Invalid reject request')
                    self._runtime.reject(principal, value['operation_id'], value['delivery_id'])
                else:
                    if (set(value) != {'expected_revision', 'expected_head', 'operation_id', 'generation', 'kind'}
                            or type(value['expected_revision']) is not int or value['expected_revision'] < 1
                            or type(value['generation']) is not int or value['generation'] < 1
                            or type(value['expected_head']) is not str
                            or not re.fullmatch(r'[0-9a-f]{64}', value['expected_head'])
                            or not reservations._request_id(value['operation_id'])
                            or value['kind'] not in ('park', 'resolve', 'writer')):
                        raise gateway.IngressError('Invalid settlement request')
                    journal = self._runtime._journal
                    journal._authorize(principal, journal._recovery_roles)
                    if journal._settlement_verifier is None:
                        raise gateway.IngressError('Settlement disabled')
                    _, _, reservation, slot, projection, _, _ = journal._shared_state()
                    now = self._runtime.intake._now()
                    if value['kind'] in ('park', 'resolve'):
                        if slot != 'release' or projection.active is None:
                            raise gateway.IngressError('No release reservation')
                        event = inbox.Event(value['kind'], projection.active, now,
                            reader_settled=value['kind'] == 'park', expected_epoch=projection.epoch)
                    else:
                        if slot != 'writer' or reservation is None:
                            raise gateway.IngressError('No writer reservation')
                        event = inbox.Event('writer_update', inbox.RunKey(journal.repository_id, 1), now,
                            expected_authorization_epoch=projection.authorization_epoch)
                    if journal.settle(principal, **value, event=event) is not True:
                        raise gateway.IngressError('Settlement unavailable')
            return gateway._response(202, '{"accepted":true}')
        except Exception:
            # Includes ambiguous journal outcomes. No caller-visible secrets or retries.
            return gateway._response(503, '{"error":"operation unavailable"}')


def lambda_handler(event, context):
    """No implicit configuration or deployment activation."""
    return gateway._response(503, '{"error":"operation unavailable"}')
