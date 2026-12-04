#!/usr/bin/env python3
"""Run the policy host over TLS with an explicitly supplied control bundle.

This standard-library runner is intended for fixtures and controlled single-host
installations. Production operators should use a qualified WSGI server.
"""
import argparse
import importlib
import json
import os
import re
import ssl
import sys
import threading
from contextlib import contextmanager
from pathlib import Path
from wsgiref.simple_server import WSGIRequestHandler, make_server

import app_host
import graph_evidence
import graph_github
import oidc_validator
import policy
import preflight_evidence
import writer_sequencer


def _graph_config(data, config, permissions):
    if not isinstance(data, dict):
        raise ValueError('Invalid workflow preflight settings')
    data = dict(data)
    if not isinstance(data.get('reviewed_sha256'), list):
        raise ValueError('Missing reviewed graph digests')
    if not isinstance(data.get('expected_job_names'), list):
        raise ValueError('Missing expected job names')
    data['reviewed_sha256'] = tuple(data['reviewed_sha256'])
    data['expected_job_names'] = tuple(data['expected_job_names'])
    graph_config = graph_evidence.GraphConfig(**data)
    matching = [rule for rule in config.rules if rule.workflow_id == graph_config.run_workflow_id
                and rule.path == graph_config.workflow_path and rule.event == graph_config.event]
    if (len(matching) != 1 or type(graph_config.run_workflow_id) is not int
            or type(graph_config.repository_id) is not int or graph_config.repository_id != config.repository_id
            or not isinstance(graph_config.preflight_job_name, str) or not graph_config.preflight_job_name
            or not graph_evidence.valid_job_names(graph_config)
            or not 1 <= len(graph_config.reviewed_sha256) <= 64
            or any(not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest)
                   for digest in graph_config.reviewed_sha256)
            or len(set(graph_config.reviewed_sha256)) != len(graph_config.reviewed_sha256)
            or graph_config.default_ref != f'refs/heads/{config.default_branch}'
            or graph_config.api_origin != config.api_origin
            or graph_config.workflow_ref != f'{config.owner}/{config.repo}/{graph_config.workflow_path}@{graph_config.default_ref}'
            or not isinstance(permissions, dict) or permissions.get('contents') != 'read'):
        raise ValueError('Preflight identity or content permission mismatch')
    return graph_config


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
    app_host.validate_installation_permissions(permissions)
    if not isinstance(secret, bytes) or not secret:
        raise app_host.HostError('Webhook secret is unavailable')
    if not callable(controls):
        raise app_host.HostError('Qualified controls are required')
    if any(type(value) is not int or value < 1 for value in (app_id, release_id, release_installation_id)):
        raise app_host.HostError('Invalid App identities')
    if app_id == release_id or config.installation_id == release_installation_id:
        raise app_host.HostError('Policy and release App identities must be independent')
    factory = lambda: app_host.installation_client(
        config, str(app_id), private_key_path, permissions,
        policy_app_id=app_id, release_app_id=release_id,
        release_installation_id=release_installation_id)
    sequencer = None
    if 'cooperating_sequencer' in settings:
        try:
            options = settings['cooperating_sequencer']
            if not isinstance(options, dict) or set(options) != {'database_path'}:
                raise ValueError('Invalid sequencer settings')
            path = options['database_path']
            if (not isinstance(path, str) or not os.path.isabs(path)
                    or path != os.path.realpath(path)):
                raise ValueError('Sequencer path must be absolute and canonical')
            queue = os.path.realpath(os.fspath(database_path))
            key = os.path.realpath(os.fspath(private_key_path))
            queue_lock = queue + '.callback-lock'
            protected = (queue, queue + '-journal', queue + '-wal', queue + '-shm',
                         queue_lock, queue_lock + '-journal', queue_lock + '-wal', queue_lock + '-shm', key)
            new_paths = (path, path + '-journal', path + '-wal', path + '-shm', path + '.lock')
            for candidate in new_paths:
                for existing in protected:
                    if candidate == existing or (os.path.exists(candidate) and os.path.exists(existing)
                                                 and os.path.samefile(candidate, existing)):
                        raise ValueError('Sequencer path collides with protected file')
            sequencer = writer_sequencer.WriterSequencer(path)
        except (TypeError, ValueError, OSError, writer_sequencer.SequencerError) as exc:
            raise app_host.HostError('Invalid cooperating sequencer configuration') from exc
    evidence = None
    if 'preflight' in settings:
        try:
            if not isinstance(settings['preflight'], dict):
                raise ValueError('Invalid preflight settings')
            data = dict(settings['preflight'])
            reader_settings = data.pop('reader')
            if (not isinstance(reader_settings, dict)
                    or set(reader_settings) != {'app_id', 'installation_id', 'private_key_path'}):
                raise ValueError('Separate reader App settings are required')
            reader_app_id = reader_settings['app_id']
            reader_installation_id = reader_settings['installation_id']
            reader_key = reader_settings['private_key_path']
            if (type(reader_app_id) is not int or reader_app_id < 1
                    or type(reader_installation_id) is not int or reader_installation_id < 1
                    or reader_app_id in (app_id, release_id)
                    or reader_installation_id in (config.installation_id, release_installation_id)
                    or not isinstance(reader_key, str) or not os.path.isabs(reader_key)
                    or reader_key != os.path.realpath(reader_key)):
                raise ValueError('Reader App identity or key path is invalid')
            policy_key = os.path.realpath(os.fspath(private_key_path))
            if (reader_key == policy_key
                    or (os.path.exists(reader_key) and os.path.exists(policy_key)
                        and os.path.samefile(reader_key, policy_key))):
                raise ValueError('Reader and policy key paths must be separate')
            multiple = 'workflows' in data
            if multiple:
                workflows = data['workflows']
                if set(data) != {'workflows'} or not isinstance(workflows, list) or not 1 <= len(workflows) <= 3:
                    raise ValueError('Expected one to three exclusive workflow preflight settings')
            else:
                workflows = [data]
            graph_configs = [_graph_config(item, config, permissions) for item in workflows]

            @contextmanager
            def reader_factory():
                client = app_host.graph_installation_client(
                    config, reader_app_id, reader_key, installation_id=reader_installation_id,
                    policy_app_id=app_id, release_app_id=release_id,
                    release_installation_id=release_installation_id)
                with app_host.installation_token_lease(client):
                    reader = graph_github.GitHubGraphReader(config.api_origin, config.owner, config.repo,
                                                           config.repository_id, client.token,
                                                           max_jobs=2)
                    reader.opener = client.opener
                    yield reader
            entries = [
                preflight_evidence.PreflightEvidence(
                    graph_config, oidc_validator.GitHubOIDCValidator(graph_config.audience), reader_factory)
                for graph_config in graph_configs
            ]
            evidence = preflight_evidence.PreflightEvidenceByWorkflow(entries) if multiple else entries[0]
        except (TypeError, ValueError, KeyError, OSError, oidc_validator.OIDCDenied) as exc:
            raise app_host.HostError('Invalid preflight configuration') from exc
    try:
        operation, fence, authorization_fence, token_authority = (
            controls(config, evidence) if evidence is not None else controls(config))
    except (TypeError, ValueError) as exc:
        raise app_host.HostError('Qualified verifier, fences and token authority are required') from exc
    if not all(callable(value) for value in (operation, fence, authorization_fence, token_authority)):
        raise app_host.HostError('Qualified verifier, fences and token authority are required')
    if evidence is not None:
        operator_operation = operation
        def operation(snapshot, github):
            return evidence.matches(snapshot) and operator_operation(snapshot, github) is True
    host = app_host.WebhookHost(config, secret, app_host.Store(database_path), factory, operation, fence,
                                authorization_fence, sequencer, token_authority=token_authority)
    return preflight_evidence.PreflightIngress(host, evidence) if evidence is not None else host



class QuietRequestHandler(WSGIRequestHandler):
    def log_message(self, format, *args):
        # Request lines can contain attacker-supplied credentials in URLs.
        pass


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
        server = make_server(args.bind, args.port, host, handler_class=QuietRequestHandler)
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
