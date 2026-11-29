#!/usr/bin/env python3
"""Run the policy host over TLS with an explicitly supplied control bundle.

This standard-library runner is intended for fixtures and controlled single-host
installations. Production operators should use a qualified WSGI server.
"""
import argparse
import importlib
import json
import re
import ssl
import sys
import threading
from pathlib import Path
from wsgiref.simple_server import make_server

import app_host
import policy


def build_host(settings, secret, private_key_path, database_path, controls):
    """Construct a host; `controls` is trusted operator-installed Python code."""
    if not isinstance(settings, dict) or not isinstance(settings.get('policy'), dict):
        raise app_host.HostError('Invalid host settings')
    policy_data = dict(settings['policy'])
    try:
        rules = tuple(policy.WorkflowRule(**rule) for rule in policy_data.pop('rules'))
        config = policy.Config(rules=rules, **policy_data)
        policy._valid_config(config)
        app_id = settings['policy_app_id']
        release_id = settings['release_app_id']
        release_installation_id = settings['release_installation_id']
        permissions = settings['permissions']
    except (KeyError, TypeError, ValueError, policy.Denied) as exc:
        raise app_host.HostError('Invalid host settings') from exc
    if not isinstance(secret, bytes) or not secret:
        raise app_host.HostError('Webhook secret is unavailable')
    if not callable(controls):
        raise app_host.HostError('Qualified controls are required')
    try:
        operation, fence, authorization_fence = controls(config)
    except (TypeError, ValueError) as exc:
        raise app_host.HostError('Qualified verifier and both fences are required') from exc
    if not all(callable(value) for value in (operation, fence, authorization_fence)):
        raise app_host.HostError('Qualified verifier and both fences are required')
    if any(type(value) is not int or value < 1 for value in (app_id, release_id, release_installation_id)):
        raise app_host.HostError('Invalid App identities')
    if app_id == release_id or config.installation_id == release_installation_id:
        raise app_host.HostError('Policy and release App identities must be independent')
    factory = lambda: app_host.installation_client(
        config, str(app_id), private_key_path, permissions,
        policy_app_id=app_id, release_app_id=release_id,
        release_installation_id=release_installation_id)
    return app_host.WebhookHost(config, secret, app_host.Store(database_path), factory, operation, fence,
                                authorization_fence)


def run(args):
    try:
        settings = json.loads(Path(args.config).read_text(encoding='utf-8'))
        secret = Path(args.webhook_secret_file).read_bytes()
        if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*', args.controls_module):
            raise app_host.HostError('Invalid control module')
        module = importlib.import_module(args.controls_module)
        host = build_host(settings, secret, args.private_key_file, args.database, module.build_controls)
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.minimum_version = ssl.TLSVersion.TLSv1_2
        tls.load_cert_chain(args.tls_cert_file, args.tls_key_file)
        server = make_server(args.bind, args.port, host)
        server.socket = tls.wrap_socket(server.socket, server_side=True)
        server.base_environ['HTTPS'] = 'on'
        server.timeout = 1
    except Exception:
        print('Host configuration unavailable or invalid', file=sys.stderr)
        return 1

    stop = threading.Event()
    failed = threading.Event()
    def worker():
        try:
            while not stop.is_set():
                if not host.process_one():
                    stop.wait(1)
        except Exception:
            print('Queue worker stopped; inspect storage before restart', file=sys.stderr)
            failed.set()
            stop.set()
    thread = threading.Thread(target=worker, name='release-policy-worker', daemon=True)
    thread.start()
    try:
        while not stop.is_set():
            server.handle_request()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        thread.join(timeout=20)
        server.server_close()
    return 1 if failed.is_set() else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('config', 'webhook-secret-file', 'private-key-file', 'database', 'tls-cert-file', 'tls-key-file', 'controls-module'):
        parser.add_argument('--' + name, required=True)
    parser.add_argument('--bind', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=8443)
    return run(parser.parse_args())


if __name__ == '__main__':
    sys.exit(main())
