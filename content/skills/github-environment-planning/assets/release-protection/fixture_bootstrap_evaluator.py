"""Read-only custom-rule evidence evaluator for the one disposable #868 fixture."""
import argparse
from contextlib import contextmanager
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import re
import ssl
import sys
import tempfile
import threading
import time
from urllib import request
from wsgiref.simple_server import make_server

import app_host
import graph_evidence
import graph_github
from host_runner import QuietRequestHandler
import oidc_validator
import policy
import preflight_evidence

OWNER = "aRustyDev"
REPO = "issue-868-disposable-bootstrap"
REPOSITORY_ID = 1483001534
API_ORIGIN = "https://api.github.com"
PREFIX = f"/repos/{OWNER}/{REPO}"
WORKFLOW_PATH = ".github/workflows/issue-868-bootstrap.yml"
AUDIENCE = "urn:arustydev:issue-868:bootstrap"
JOB_NAMES = ("Bootstrap preflight", "Release canary")
OPT_IN = "ISSUE868_BOOTSTRAP_OPT_IN"
GRAPH_SCOPES = {"actions": "read", "contents": "read"}
SNAPSHOT_SCOPES = {"actions": "read", "actions_variables": "read", "deployments": "read"}


@dataclass(frozen=True)
class Reader:
    app_id: int
    installation_id: int
    private_key_path: str


@dataclass(frozen=True)
class Settings:
    rule_app_id: int
    rule_installation_id: int
    protection_rule_id: int
    environment_id: int
    workflow_id: int
    head_sha: str
    workflow_sha256: str
    graph_reader: Reader
    snapshot_reader: Reader

    @classmethod
    def parse(cls, data):
        data = dict(data)
        for name in ("graph_reader", "snapshot_reader"):
            data[name] = Reader(**data[name])
        settings = cls(**data)
        app_ids = (settings.rule_app_id, settings.graph_reader.app_id, settings.snapshot_reader.app_id)
        installation_ids = (settings.rule_installation_id, settings.graph_reader.installation_id,
                            settings.snapshot_reader.installation_id)
        identities = (*app_ids, *installation_ids, settings.protection_rule_id,
                      settings.environment_id, settings.workflow_id)
        if (any(type(value) is not int or value < 1 for value in identities)
                or len(set(app_ids)) != 3 or len(set(installation_ids)) != 3
                or not re.fullmatch(r"[0-9a-f]{40}", settings.head_sha)
                or not re.fullmatch(r"[0-9a-f]{64}", settings.workflow_sha256)):
            raise ValueError("Invalid independent fixture pins")
        paths = (settings.graph_reader.private_key_path, settings.snapshot_reader.private_key_path)
        if (any(not os.path.isabs(path) or path != os.path.realpath(path) or not os.path.isfile(path)
                for path in paths) or os.path.samefile(*paths)):
            raise ValueError("Expected separate canonical key paths")
        return settings

    def policy_config(self):
        rule = policy.WorkflowRule(self.workflow_id, WORKFLOW_PATH, "push", "bootstrap")
        return policy.Config(OWNER, REPO, REPOSITORY_ID, self.rule_installation_id, "main", "release",
                             self.environment_id, OPT_IN, (rule,))

    def graph_config(self):
        ref = "refs/heads/main"
        return graph_evidence.GraphConfig(
            REPOSITORY_ID, self.workflow_id, f"{OWNER}/{REPO}/{WORKFLOW_PATH}@{ref}", WORKFLOW_PATH,
            ref, "push", AUDIENCE, JOB_NAMES[0], (self.workflow_sha256,), JOB_NAMES)


def _opener():
    return request.build_opener(request.ProxyHandler({}), app_host.NoRedirect())


@contextmanager
def reader_lease(config, reader, scopes):
    if ((config.owner, config.repo, config.repository_id, config.api_origin)
            != (OWNER, REPO, REPOSITORY_ID, API_ORIGIN)
            or scopes not in (GRAPH_SCOPES, SNAPSHOT_SCOPES)):
        raise app_host.HostError("Unexpected fixture reader grants")
    app = app_host.GitHubClient(API_ORIGIN, app_host.app_jwt(str(reader.app_id), reader.private_key_path))
    app.opener = _opener()
    identity = app.get("/app")
    installation = app.get(f"/app/installations/{reader.installation_id}")
    if (type(identity.get("id")) is not int or identity["id"] != reader.app_id
            or type(installation.get("id")) is not int or installation["id"] != reader.installation_id
            or type(installation.get("app_id")) is not int or installation["app_id"] != reader.app_id
            or installation.get("repository_selection") != "selected"
            or installation.get("account", {}).get("login", "").lower() != OWNER.lower()
            or installation.get("permissions") != {**scopes, "metadata": "read"}):
        raise app_host.HostError("Fixture reader installation or grants changed")
    client = app_host._scoped_installation_client(config, app, reader.installation_id, scopes,
                                                  opener=app.opener)
    with app_host.installation_token_lease(client):
        yield client


class Evaluator(app_host.WebhookHost):
    """Use the signed production ingress with a separate read-only worker."""

    def __init__(self, settings, secret, store, evidence, snapshot_reader):
        super().__init__(settings.policy_config(), secret, store, snapshot_reader)
        self.settings = settings
        self.evidence = evidence
        self.snapshot_reader = snapshot_reader
        self.result_path = Path(store.path + ".bootstrap-evidence.json")

    def _read(self, parsed):
        with self.snapshot_reader() as github:
            snapshot = policy._snapshot(self.config, parsed, github)
            rule = github.get(f"{PREFIX}/environments/release/deployment_protection_rules/"
                              f"{self.settings.protection_rule_id}")
            app_id = rule.get("app", {}).get("id")
            rule_id = rule.get("id")
            if (type(app_id) is not int or app_id != self.settings.rule_app_id
                    or type(rule_id) is not int or rule_id != self.settings.protection_rule_id
                    or rule.get("enabled") is not True):
                raise policy.Denied("Fixture rule identity or state changed")
        if (snapshot["attempt"] != 1 or snapshot["operation"] != "bootstrap"
                or snapshot["sha"] != self.settings.head_sha):
            raise policy.Denied("Fixture run does not match")
        jobs = self.evidence.match_observation(snapshot)
        if jobs is None:
            raise policy.Denied("Fixture preflight evidence does not match")
        return snapshot, jobs

    def _publish(self, snapshot, jobs, delivery):
        result = {
            "schema": "issue-868-disposable-bootstrap/v1",
            "repository": f"{OWNER}/{REPO}", "repository_id": REPOSITORY_ID,
            "delivery": delivery, "deployment_id": snapshot["deployment_id"],
            "environment": "release", "environment_id": self.settings.environment_id,
            "event": "push", "run_id": snapshot["run_id"], "attempt": snapshot["attempt"],
            "head_sha": snapshot["sha"], "workflow_id": self.settings.workflow_id,
            "workflow_path": WORKFLOW_PATH, "workflow_sha256": self.settings.workflow_sha256,
            "rule_app_id": self.settings.rule_app_id, "rule_installation_id": self.settings.rule_installation_id,
            "protection_rule_id": self.settings.protection_rule_id, "observed_at_unix": int(time.time()),
            **asdict(jobs),
        }
        with tempfile.NamedTemporaryFile(mode="w", dir=self.result_path.parent, encoding="utf-8") as stream:
            json.dump(result, stream, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
            os.link(stream.name, self.result_path)
            directory = os.open(self.result_path.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)

    def process_one(self):
        item = self.store.claim()
        if item is None:
            return False
        delivery, raw, signature, event = item
        try:
            parsed = policy._parse_request(self.config, raw, signature, event, self.secret)
            if parsed["sha"] != self.settings.head_sha or parsed["event"] != "push":
                raise policy.Denied("Unexpected fixture push")
            first = self._read(parsed)
            second = self._read(parsed)
            if first != second:
                raise policy.Denied("Fixture snapshot changed during evaluation")
            self._publish(*second, delivery)
        except Exception:
            self.store.finish(delivery, "needs_reconciliation")
            print("Fixture evidence unavailable. Inspect the isolated queue.", file=sys.stderr, flush=True)
        else:
            self.store.finish(delivery, "awaiting_reconciliation")
            print("Fixture evidence recorded for operator review.", flush=True)
        return True


def build_evaluator(settings, secret, database_path):
    config = settings.policy_config()
    oidc = oidc_validator.GitHubOIDCValidator(AUDIENCE)

    def pinned_claims(token, issuer, audience):
        claims = oidc(token, issuer, audience)
        if claims.get("sha") != settings.head_sha or claims.get("workflow_sha") != settings.head_sha:
            raise oidc_validator.OIDCDenied("OIDC commit does not match the fixture pin")
        return claims

    @contextmanager
    def graph_reader():
        with reader_lease(config, settings.graph_reader, GRAPH_SCOPES) as client:
            reader = graph_github.GitHubGraphReader(API_ORIGIN, OWNER, REPO, REPOSITORY_ID,
                                                   client.token, max_jobs=2)
            reader.opener = client.opener
            yield reader

    evidence = preflight_evidence.PreflightEvidence(settings.graph_config(), pinned_claims, graph_reader,
                                                     capacity=4, max_inflight=1)
    store = app_host.Store(database_path)
    evaluator = Evaluator(settings, secret, store, evidence,
                          lambda: reader_lease(config, settings.snapshot_reader, SNAPSHOT_SCOPES))
    if os.path.lexists(evaluator.result_path):
        raise app_host.HostError("Fixture evidence already exists")
    return preflight_evidence.PreflightIngress(evaluator, evidence)


def serve(args):
    settings = Settings.parse(json.loads(Path(args.config).read_text(encoding="utf-8")))
    webhook = build_evaluator(settings, Path(args.webhook_secret_file).read_bytes(), args.database)
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.minimum_version = ssl.TLSVersion.TLSv1_2
    tls.load_cert_chain(args.tls_cert_file, args.tls_key_file)
    stop = threading.Event()
    failed = threading.Event()

    def worker():
        try:
            while not stop.is_set():
                if not webhook.process_one():
                    stop.wait(0.25)
        except Exception:
            print("Fixture evaluator stopped. Inspect the isolated queue.", file=sys.stderr, flush=True)
            failed.set()
            stop.set()

    with make_server(args.bind, args.port, webhook, handler_class=QuietRequestHandler) as server:
        server.socket = tls.wrap_socket(server.socket, server_side=True)
        server.base_environ["HTTPS"] = "on"
        server.timeout = 1
        thread = threading.Thread(target=worker, name="fixture-evidence-worker", daemon=True)
        thread.start()
        try:
            while not stop.is_set():
                server.handle_request()
        except KeyboardInterrupt:
            pass
        finally:
            stop.set()
            thread.join(timeout=30)
    return 1 if failed.is_set() else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest="command", required=True)
    initialize = subcommands.add_parser("initialize-queue", help="Initialize a reviewed new fixture queue offline.")
    initialize.add_argument("--database", required=True)
    run = subcommands.add_parser("serve")
    for name in ("config", "webhook-secret-file", "database", "tls-cert-file", "tls-key-file"):
        run.add_argument("--" + name, required=True)
    run.add_argument("--bind", default="127.0.0.1")
    run.add_argument("--port", type=int, default=8443)
    args = parser.parse_args()
    try:
        if args.command == "initialize-queue":
            app_host.Store.initialize_fresh_offline(args.database, operator_attests_new_and_reviewed=True)
            return 0
        return serve(args)
    except Exception:
        print("Fixture evaluator configuration or queue unavailable.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
