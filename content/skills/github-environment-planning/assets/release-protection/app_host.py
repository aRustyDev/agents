"""Single-host GitHub App webhook ingress and durable policy worker.

Run only behind a TLS-terminating WSGI server with a persistent local SQLite
volume. The caller must supply a qualified operation verifier and independent
admission and authorization-change controls before any approval is possible.
"""
import base64
import hashlib
import hmac
import json
import os
import re
import sqlite3
import stat
import subprocess
import time
from contextlib import closing, contextmanager
from urllib import error, request
from urllib.parse import urlsplit

import policy
import writer_sequencer


MAX_BODY = 1024 * 1024
MAX_RESPONSE = 2 * 1024 * 1024


class HostError(Exception):
    pass


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise HostError("GitHub API redirected")


def _b64(value):
    return base64.urlsafe_b64encode(value).rstrip(b"=")


def app_jwt(app_id, private_key_path, now=None):
    if not isinstance(app_id, str) or not re.fullmatch(r"[1-9][0-9]*", app_id):
        raise HostError("App JWT requires the numeric App ID")
    now = int(time.time()) if now is None else int(now)
    header = _b64(json.dumps({"alg": "RS256", "typ": "JWT"}, separators=(",", ":")).encode())
    payload = _b64(json.dumps({"iat": now - 60, "exp": now + 540, "iss": app_id}, separators=(",", ":")).encode())
    data = header + b"." + payload
    try:
        signature = subprocess.run(["openssl", "dgst", "-sha256", "-sign", str(private_key_path)],
                                   input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   timeout=10, check=True).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        raise HostError("Cannot sign GitHub App JWT") from exc
    return (data + b"." + _b64(signature)).decode("ascii")


class GitHubClient:
    def __init__(self, origin, token):
        parsed = urlsplit(origin)
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
                or parsed.query or parsed.fragment or parsed.path not in ("", "/api/v3")):
            raise HostError("Invalid GitHub API origin")
        if not token or any(c.isspace() for c in token):
            raise HostError("Missing API token")
        self.origin = origin.rstrip("/")
        self.token = token
        self.opener = request.build_opener(NoRedirect())

    def _request(self, method, path, body=None, *, expected_status=None):
        # Only relative, normalized paths are accepted; callback URLs are never fetched.
        if (not isinstance(path, str) or not path.startswith("/") or path.startswith("//")
                or "?" in path or "#" in path or "\\" in path
                or any(part in (".", "..") for part in path.split("/"))):
            raise HostError("Invalid GitHub API path")
        data = None if body is None else json.dumps(body, separators=(",", ":")).encode()
        req = request.Request(self.origin + path, data=data, method=method,
                              headers={"Accept": "application/vnd.github+json",
                                       "Authorization": "Bearer " + self.token,
                                       "X-GitHub-Api-Version": "2022-11-28",
                                       "Content-Type": "application/json",
                                       "User-Agent": "repo-init-release-policy"})
        try:
            with self.opener.open(req, timeout=10) as response:
                data = response.read(MAX_RESPONSE + 1)
                callback = (method == "POST" and re.fullmatch(
                    r"/repos/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/actions/runs/[1-9][0-9]*/deployment_protection_rule",
                    path))
                if (response.status < 200 or response.status >= 300 or len(data) > MAX_RESPONSE
                        or (callback and response.status != 204)
                        or (expected_status is not None and response.status != expected_status)):
                    raise HostError("Invalid GitHub API response")
        except (error.URLError, TimeoutError, OSError) as exc:
            raise HostError("GitHub API unavailable") from exc
        if not data:
            return None
        try:
            return json.loads(data)
        except (ValueError, UnicodeDecodeError) as exc:
            raise HostError("Invalid GitHub API response") from exc

    def get(self, path):
        return self._request("GET", path)

    def list_attempt_jobs(self, owner, repo, repository_id, run_id, attempt, *, max_jobs=None):
        """Read every job in an exact attempt using the existing bounded graph reader.

        Repository identity and limits must come from reviewed host configuration,
        not a webhook or receipt. This provides data, not receipt verification.
        """
        try:
            import graph_github
        except ImportError as exc:
            raise HostError("Attempt jobs reader dependencies unavailable") from exc
        try:
            reader = graph_github.GitHubGraphReader(
                self.origin, owner, repo, repository_id, self.token, max_jobs=max_jobs)
            # Use the host's no-redirect transport and the same scoped token.
            reader.opener = self.opener
            return reader.list_jobs(run_id, attempt)
        except graph_github.GraphGitHubError as exc:
            raise HostError("Attempt jobs unavailable or inconsistent") from exc

    def post(self, path, body):
        return self._request("POST", path, body)

    def patch_variable(self, path, body):
        """Update a repository variable only on the documented 204 response."""
        if (not isinstance(path, str)
                or not re.fullmatch(r"/repos/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/actions/variables/[A-Z][A-Z0-9_]*", path)
                or not isinstance(body, dict) or set(body) != {"value"} or body["value"] not in ("true", "false")):
            raise HostError("Invalid repository variable path")
        return self._request("PATCH", path, body, expected_status=204)


def validate_installation_permissions(permissions):
    """Validate reviewed repository-scoped App permission configuration."""
    if not isinstance(permissions, dict) or permissions.get("deployments") != "write":
        raise HostError("Missing deployment rule permission")
    if permissions.get("actions") != "read" or permissions.get("actions_variables") != "read":
        raise HostError("Missing metadata read permissions")
    if any(not isinstance(key, str) or not re.fullmatch(r"[a-z][a-z0-9_]*", key)
           or value not in ("read", "write") or (value == "write" and key != "deployments")
           for key, value in permissions.items()):
        raise HostError("Unapproved App permissions")


def installation_client(config, app_id, private_key_path, permissions, *, policy_app_id,
                        release_app_id, release_installation_id):
    identities = (policy_app_id, release_app_id, release_installation_id, config.installation_id)
    if any(type(value) is not int or value < 1 for value in identities):
        raise HostError("Missing configured App identity")
    if policy_app_id == release_app_id or config.installation_id == release_installation_id:
        raise HostError("Policy and release App identities must be independent")
    if app_id != str(policy_app_id):
        raise HostError("JWT issuer does not match the configured policy App ID")
    validate_installation_permissions(permissions)
    app = GitHubClient(config.api_origin, app_jwt(app_id, private_key_path))
    app_info = app.get("/app")
    installation = app.get(f"/app/installations/{config.installation_id}")
    if (not isinstance(app_info, dict) or type(app_info.get("id")) is not int
            or app_info["id"] != policy_app_id or not isinstance(installation, dict)
            or type(installation.get("id")) is not int
            or installation["id"] != config.installation_id
            or type(installation.get("app_id")) is not int
            or installation["app_id"] != policy_app_id):
        raise HostError("Policy App or installation identity does not match")
    response = app.post(f"/app/installations/{config.installation_id}/access_tokens",
                        {"repository_ids": [config.repository_id], "permissions": permissions})
    if not isinstance(response, dict):
        raise HostError("Installation token unavailable")
    repositories = response.get("repositories")
    returned_permissions = response.get("permissions")
    if (not isinstance(repositories, list) or len(repositories) != 1
            or repositories[0].get("id") != config.repository_id
            or not isinstance(returned_permissions, dict)
            or any(returned_permissions.get(key) != value for key, value in permissions.items())
            or set(returned_permissions) - (set(permissions) | {"metadata"})
            or ("metadata" in returned_permissions and returned_permissions["metadata"] != "read")):
        raise HostError("Installation token scope could not be verified")
    return GitHubClient(config.api_origin, response.get("token", ""))


class Store:
    """SQLite-backed queue and callback mutex on one host and persistent volume."""
    def __init__(self, path):
        self.path = os.path.abspath(os.fspath(path))
        try:
            parent = os.stat(os.path.dirname(self.path), follow_symlinks=False)
            if (not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.geteuid()
                    or parent.st_mode & 0o022):
                raise HostError("Delivery database directory must be owned by the host and not group/world writable")
        except OSError as exc:
            raise HostError("Delivery database directory unavailable") from exc
        self.lock_path = self.path + ".callback-lock"
        self._prepare_file(self.path)
        self._prepare_file(self.lock_path)
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS deliveries (delivery TEXT PRIMARY KEY, digest TEXT UNIQUE NOT NULL, body BLOB NOT NULL, signature TEXT NOT NULL, event TEXT NOT NULL, status TEXT NOT NULL)")
            columns = {row[1] for row in db.execute("PRAGMA table_info(deliveries)")}
            if "target" not in columns:
                # Legacy records have unknown targets. Every record that may
                # have produced a callback blocks claims globally until an
                # operator resolves and safely maps it offline.
                db.execute("ALTER TABLE deliveries ADD COLUMN target TEXT")
            db.execute("CREATE INDEX IF NOT EXISTS deliveries_target_status ON deliveries(target, status)")

    @staticmethod
    def _prepare_file(path):
        try:
            fd = os.open(path, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
            with os.fdopen(fd, "rb") as file:
                info = os.fstat(file.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077:
                    raise HostError("Delivery database must be a private regular file")
        except OSError as exc:
            raise HostError("Delivery database unavailable") from exc

    def _connect(self, path=None):
        return sqlite3.connect(self.path if path is None else path, timeout=30)

    def enqueue(self, delivery, raw, signature, event, repository_id, run_id):
        if any(type(value) is not int or value < 1 for value in (repository_id, run_id)):
            raise HostError("Invalid callback target")
        # Conservatively quarantine the whole run: the GitHub callback is
        # addressed by run and environment, while environment IDs can change.
        target = json.dumps([repository_id, run_id], separators=(",", ":"))
        try:
            with closing(self._connect()) as db, db:
                db.execute("INSERT INTO deliveries (delivery, digest, body, signature, event, status, target) "
                           "VALUES (?, ?, ?, ?, ?, 'queued', ?)",
                           (delivery, hashlib.sha256(raw).hexdigest(), raw, signature, event, target))
                return True
        except sqlite3.IntegrityError:
            return False

    def claim(self):
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM deliveries WHERE target IS NULL AND "
                          "status IN ('queued', 'processing', 'needs_reconciliation', 'completed', 'reconciled') LIMIT 1").fetchone():
                return None
            row = db.execute(
                "SELECT q.delivery, q.body, q.signature, q.event FROM deliveries AS q "
                "WHERE q.status='queued' AND NOT EXISTS "
                "(SELECT 1 FROM deliveries AS held WHERE held.target=q.target "
                "AND held.status IN ('processing', 'needs_reconciliation', 'completed', 'reconciled')) "
                "ORDER BY q.rowid LIMIT 1").fetchone()
            if row:
                db.execute("UPDATE deliveries SET status='processing' WHERE delivery=?", (row[0],))
            return row

    def finish(self, delivery, status):
        if status not in ("completed", "needs_reconciliation"):
            raise HostError("Invalid delivery state")
        with closing(self._connect()) as db, db:
            changed = db.execute("UPDATE deliveries SET status=? WHERE delivery=? AND status='processing'",
                                 (status, delivery)).rowcount
            if changed != 1:
                raise HostError("Delivery is not being processed")

    def reconcile(self, delivery):
        """Record reconciliation without reopening the callback target."""
        with closing(self._connect()) as db, db:
            changed = db.execute("UPDATE deliveries SET status='reconciled' WHERE delivery=? "
                                 "AND status='needs_reconciliation' AND target IS NOT NULL", (delivery,)).rowcount
            if changed != 1:
                raise HostError("Delivery requires offline reconciliation")

    @contextmanager
    def callback_lock(self, key):
        # A separate SQLite transaction serializes callbacks on this host while
        # leaving the delivery queue available to acknowledge new webhooks.
        # This lock is NOT an independent GitHub admission fence.
        db = self._connect(self.lock_path)
        try:
            db.execute("BEGIN IMMEDIATE")
            yield
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()


class WebhookHost:
    def __init__(self, config, webhook_secret, store, client_factory, operation_verifier=None, fence=None,
                 authorization_fence=None, cooperating_sequencer=None):
        policy._valid_config(config)
        if not isinstance(webhook_secret, bytes) or not webhook_secret:
            raise HostError("Missing webhook secret")
        self.config = config
        self.secret = webhook_secret
        self.store = store
        self.client_factory = client_factory
        self.operation_verifier = operation_verifier
        self.fence = fence
        self.authorization_fence = authorization_fence
        if cooperating_sequencer is not None and not isinstance(cooperating_sequencer, writer_sequencer.WriterSequencer):
            raise HostError('Invalid cooperating sequencer')
        self.cooperating_sequencer = cooperating_sequencer

    def __call__(self, environ, start_response):
        def respond(status, message):
            content = message.encode("ascii")
            start_response(status, [("Content-Type", "text/plain"), ("Content-Length", str(len(content)))])
            return [content]
        if environ.get("REQUEST_METHOD") != "POST" or environ.get("PATH_INFO") != "/webhook":
            return respond("404 Not Found", "Not found")
        # Do not trust X-Forwarded-Proto; the WSGI server/ingress must set scheme.
        if environ.get("wsgi.url_scheme") != "https":
            return respond("403 Forbidden", "HTTPS required")
        try:
            length = int(environ.get("CONTENT_LENGTH", ""))
            if not 0 < length <= MAX_BODY:
                return respond("413 Payload Too Large", "Invalid body size")
            delivery = environ.get("HTTP_X_GITHUB_DELIVERY", "")
            if not re.fullmatch(r"[0-9a-fA-F-]{36}", delivery):
                return respond("400 Bad Request", "Invalid delivery ID")
            raw = environ["wsgi.input"].read(length)
            if len(raw) != length:
                return respond("400 Bad Request", "Incomplete body")
            signature = environ.get("HTTP_X_HUB_SIGNATURE_256", "")
            event = environ.get("HTTP_X_GITHUB_EVENT", "")
            if event == "ping":
                policy._validate_signature(raw, signature, self.secret)
                if not isinstance(json.loads(raw), dict):
                    return respond("400 Bad Request", "Invalid ping payload")
                return respond("200 OK", "Ping accepted")
            # Authenticate and validate before allowing a request to occupy durable state.
            parsed = policy._parse_request(self.config, raw, signature, event, self.secret)
            if not self.store.enqueue(delivery, raw, signature, event, self.config.repository_id, parsed["run_id"]):
                return respond("202 Accepted", "Delivery already recorded")
        except (OSError, sqlite3.Error):
            return respond("503 Service Unavailable", "Delivery storage unavailable")
        except (ValueError, TypeError, UnicodeError, KeyError, policy.Denied):
            return respond("400 Bad Request", "Delivery rejected")
        return respond("202 Accepted", "Delivery queued")

    def process_one(self):
        item = self.store.claim()
        if item is None:
            return False
        delivery, raw, signature, event = item
        try:
            if not all(callable(value) for value in (self.operation_verifier, self.fence, self.authorization_fence)):
                raise HostError("Qualified operation verifier and both independent fences are required")
            def authorize_and_callback():
                client = self.client_factory()
                return policy.approve(self.config, raw, signature, event, self.secret, client,
                                      self.operation_verifier, self.store.callback_lock, self.fence,
                                      self.authorization_fence)
            if self.cooperating_sequencer is None:
                authorize_and_callback()
            else:
                self.cooperating_sequencer.run('callback', authorize_and_callback)
        except Exception:
            # The callback may have succeeded before a network failure or process
            # interruption. Never automatically replay an ambiguous approval.
            self.store.finish(delivery, "needs_reconciliation")
            return True
        self.store.finish(delivery, "completed")
        return True
