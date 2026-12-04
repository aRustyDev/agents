"""Experimental SigV4 client for a journal service; not an authorization fence.

The service must be independently administered and authenticated, run over
verified TLS, and exclude direct writes and invocations. This module does not
establish any of those controls, qualify a recovery verifier, or bind a GitHub
callback to an attempt. A returned intent does not authorize a GitHub effect.
It is not wired into the host and does not implement the older checkpoint CAS
protocol: the service creates the operation ID when reserving.

This client does not compare a head's digest with the protected local snapshot.
Before reserving or performing any effect, a qualified integration must compare
the current complete snapshot with that digest under the same exclusive
boundary held through reservation and the effect. Fetching a fresh head and
calling ``reserve`` alone can accept an old local database after rollback.
"""
import json
import hashlib
import re
import ssl
import urllib.request

import experimental_blob_authority as blob
import experimental_checkpoint as checkpoint
import experimental_history_authority as history


class ClientError(Exception):
    """The journal request was denied, invalid or its outcome is uncertain."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class HTTPSOnce:
    """One verified TLS request with redirects and proxy use disabled."""
    def __init__(self, *, timeout=10):
        if type(timeout) not in (int, float) or not 0 < timeout <= 30:
            raise ClientError('Invalid transport timeout')
        self._timeout = timeout
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect(),
                                                   urllib.request.HTTPSHandler(context=ssl.create_default_context()))

    def request(self, method, url, body, headers):
        request = urllib.request.Request(url, data=body if method == 'POST' else None,
                                         headers=headers, method=method)
        with self._opener.open(request, timeout=self._timeout) as response:
            data = response.read(1024 * 1024 + 1)
            if len(data) > 1024 * 1024:
                raise ClientError('Response too large')
            return response.status, data


class SigV4Signer:
    """Sign locally using explicitly supplied botocore credentials.

    Botocore is an optional deployment dependency. Its credential source and
    expiration are caller responsibilities; only frozen credentials are used
    for an individual signature. This class performs no HTTP request.
    """
    def __init__(self, credentials, region):
        if (type(region) is not str or not re.fullmatch(r'[a-z]{2}(?:-gov)?-[a-z]+-[0-9]+', region)
                or not callable(getattr(credentials, 'get_frozen_credentials', None))):
            raise ClientError('Invalid signer configuration')
        self._credentials, self._region = credentials, region

    def sign(self, method, url, body):
        from botocore.auth import SigV4Auth
        from botocore.awsrequest import AWSRequest
        frozen = self._credentials.get_frozen_credentials()
        request = AWSRequest(method=method, url=url, data=body if method == 'POST' else None,
                             headers={'Content-Type': 'application/json'})
        SigV4Auth(frozen, 'execute-api', self._region).add_auth(request)
        return dict(request.headers.items())


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True,
                      allow_nan=False).encode('ascii')


def _unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError('duplicate field')
        result[key] = value
    return result


class JournalApiClient:
    """Call only the pinned API's read and server-generated reservation routes.

    The signer and transport are trusted injected boundaries; only the supplied
    HTTPSOnce implementation provides the documented TLS/no-redirect behavior.
    No request is retried here, including after a timeout or ambiguous reply.
    """
    def __init__(self, *, region, account_id, api_id, stage, domain, repository_id, signer, transport):
        if (type(region) is not str or not re.fullmatch(r'[a-z]{2}(?:-gov)?-[a-z]+-[0-9]+', region)
                or type(account_id) is not str or not re.fullmatch(r'[0-9]{12}', account_id)
                or type(api_id) is not str or not re.fullmatch(r'[a-z0-9]{10}', api_id)
                or type(stage) is not str or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', stage)
                or type(domain) is not str or not re.fullmatch(r'[0-9a-f]{64}', domain)
                or type(repository_id) is not int or not 0 < repository_id < 2**63
                or not callable(getattr(signer, 'sign', None))
                or not callable(getattr(transport, 'request', None))):
            raise ClientError('Invalid pinned journal API configuration')
        if type(signer) is SigV4Signer and signer._region != region:
            raise ClientError('Signer region does not match the pinned API')
        self._origin = f'https://{api_id}.execute-api.{region}.amazonaws.com/{stage}'
        # The API Gateway hostname does not encode its account ID; independent
        # reviewed deployment identity must bind account and API ID externally.
        self._account_id, self._domain, self._repository_id = account_id, domain, repository_id
        self._signer, self._transport = signer, transport

    def _call(self, method, path, body=b''):
        try:
            url = self._origin + path
            headers = self._signer.sign(method, url, body)
            if type(headers) is not dict:
                raise ValueError('invalid signature')
            status, raw = self._transport.request(method, url, body, headers)
            if type(status) is not int or status != 200 or type(raw) is not bytes or len(raw) > 1024 * 1024:
                raise ValueError('invalid response')
            result = json.loads(raw, object_pairs_hook=_unique,
                                parse_constant=lambda _: (_ for _ in ()).throw(ValueError('invalid constant')))
            if type(result) is not dict or _canonical(result) != raw:
                raise ValueError('noncanonical response')
            return result
        except Exception:
            # Provider errors may contain credentials, headers, or payloads.
            # An exception after a write may mean an intent was persisted.
            raise ClientError('Journal unavailable or outcome uncertain') from None

    def head(self):
        response = self._call('GET', '/v1/head')
        try:
            if set(response) != {'record'} or type(response['record']) is not dict:
                raise ValueError('invalid head')
            record = blob._decode(_canonical(response['record']))
            if (record.domain != self._domain or (record.phase == 'intent'
                    and record.target.repository_id != self._repository_id)):
                raise ValueError('wrong authority')
            return record
        except Exception:
            raise ClientError('Journal head rejected') from None

    def history(self):
        """Reconstruct canonical v2 bytes from the bounded history projection."""
        response = self._call('GET', '/v1/history')
        try:
            entries = response['entries']
            if set(response) != {'entries'} or type(entries) is not list or not 1 <= len(entries) <= 10000:
                raise ValueError('invalid history')
            result, previous = [], '0' * 64
            for sequence, item in enumerate(entries):
                if type(item) is not dict or set(item) != {'record', 'recovery'} or type(item['record']) is not dict:
                    raise ValueError('invalid projection')
                record = blob._decode(_canonical(item['record']))
                if (record.generation != sequence or record.domain != self._domain
                        or (record.phase == 'intent' and record.target.repository_id != self._repository_id)):
                    raise ValueError('wrong history context')
                raw = history._entry(sequence, previous, record, item['recovery'])
                if len(raw) > 2048:
                    raise ValueError('history entry too large')
                result.append(raw)
                previous = hashlib.sha256(raw).hexdigest()
            return tuple(result)
        except Exception:
            raise ClientError('Journal history rejected') from None

    def reserve(self, expected, target):
        """Return a validated server-created intent, or fail without an effect.

        This method does not validate local state against ``expected.digest``.
        """
        try:
            checkpoint._validate(expected)
            checkpoint._validate_target(target)
            if (expected.phase != 'settled' or expected.domain != self._domain
                    or target.repository_id != self._repository_id):
                raise ValueError('wrong context')
            from dataclasses import asdict
            request = _canonical({'expected': json.loads(blob._encode(expected)), 'target': asdict(target)})
        except Exception:
            raise ClientError('Invalid reservation context') from None
        response = self._call('POST', '/v1/intents', request)
        try:
            if (set(response) != {'reserved', 'record'} or response['reserved'] is not True
                    or type(response['record']) is not dict):
                raise ValueError('not reserved')
            intent = blob._decode(_canonical(response['record']))
            if (intent.domain != self._domain or intent.phase != 'intent'
                    or intent.generation != expected.generation + 1 or intent.digest != expected.digest
                    or intent.target != target or intent.target.repository_id != self._repository_id):
                raise ValueError('reservation mismatch')
            return intent
        except Exception:
            raise ClientError('Reservation denied or outcome uncertain') from None
