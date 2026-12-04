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
from urllib.parse import quote, urlsplit

import policy
import writer_sequencer


MAX_BODY = 1024 * 1024
MAX_RESPONSE = 2 * 1024 * 1024
_ADOPTION_SCHEMA = ("CREATE TABLE queue_adoption (singleton INTEGER NOT NULL PRIMARY KEY "
                    "CHECK(singleton=1), version INTEGER NOT NULL CHECK(version=1), "
                    "origin TEXT NOT NULL CHECK(origin IN ('fresh', 'reviewed_legacy')))")
_LEGACY_DELIVERY_SCHEMA = ("CREATE TABLE deliveries (delivery TEXT PRIMARY KEY, digest TEXT UNIQUE NOT NULL, "
                           "body BLOB NOT NULL, signature TEXT NOT NULL, event TEXT NOT NULL, status TEXT NOT NULL)")
_DELIVERY_SCHEMA = _LEGACY_DELIVERY_SCHEMA[:-1] + ", target TEXT)"
_DELIVERY_INDEX = "CREATE INDEX deliveries_target_status ON deliveries(target, status)"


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
    except (OSError, subprocess.SubprocessError):
        raise HostError("Cannot sign GitHub App JWT") from None
    return (data + b"." + _b64(signature)).decode("ascii")


class GitHubClient:
    def __init__(self, origin, token):
        parsed = urlsplit(origin)
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
                or parsed.query or parsed.fragment or parsed.path not in ("", "/api/v3")):
            raise HostError("Invalid GitHub API origin")
        if not isinstance(token, str) or not token or any(c.isspace() for c in token):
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
        except (error.URLError, TimeoutError, OSError):
            raise HostError("GitHub API unavailable") from None
        if not data:
            return None
        try:
            return json.loads(data)
        except (ValueError, UnicodeDecodeError):
            raise HostError("Invalid GitHub API response") from None

    def get(self, path):
        return self._request("GET", path)

    def list_attempt_jobs(self, owner, repo, repository_id, run_id, attempt, *, max_jobs=None):
        """Read every job in an exact attempt using the existing bounded graph reader.

        Repository identity and limits must come from reviewed host configuration,
        not a webhook or receipt. This provides data, not receipt verification.
        """
        try:
            import graph_github
        except ImportError:
            raise HostError("Attempt jobs reader dependencies unavailable") from None
        try:
            reader = graph_github.GitHubGraphReader(
                self.origin, owner, repo, repository_id, self.token, max_jobs=max_jobs)
            # Use the host's no-redirect transport and the same scoped token.
            reader.opener = self.opener
            return reader.list_jobs(run_id, attempt)
        except graph_github.GraphGitHubError:
            raise HostError("Attempt jobs unavailable or inconsistent") from None

    def post(self, path, body):
        return self._request("POST", path, body)

    def patch_variable(self, path, body):
        """Update a repository variable only on the documented 204 response."""
        if (not isinstance(path, str)
                or not re.fullmatch(r"/repos/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/actions/variables/[A-Z][A-Z0-9_]*", path)
                or not isinstance(body, dict) or set(body) != {"value"} or body["value"] not in ("true", "false")):
            raise HostError("Invalid repository variable path")
        return self._request("PATCH", path, body, expected_status=204)

    def revoke_installation_token(self):
        """Revoke this exact installation token using GitHub's 204 endpoint."""
        try:
            return self._request("DELETE", "/installation/token", expected_status=204)
        except Exception:
            raise HostError("Installation token revocation unavailable") from None


@contextmanager
def installation_token_lease(client, *, revoke_on_success=True):
    """Revoke on settlement, preserving earlier failure and quarantine."""
    revoke = getattr(client, 'revoke_installation_token', None)
    if not callable(revoke):
        raise HostError("Installation token revocation unavailable")
    try:
        yield client
    except BaseException:
        try:
            revoke()
        except BaseException:
            # Preserve the original failure; callers retain uncertainty.
            pass
        raise
    else:
        if revoke_on_success:
            revoke()


class _AuthorityClient:
    """Check the independently held lifecycle reservation at each POST."""
    def __init__(self, client, authority, target):
        self._client, self._authority, self._target = client, authority, target

    def __getattr__(self, name):
        return getattr(self._client, name)

    def post(self, path, body):
        if self._authority.confirm(self._target) is not True:
            raise HostError('Token authority lost before callback')
        return self._client.post(path, body)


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
    return _scoped_installation_client(config, app, config.installation_id, permissions)


def graph_installation_client(config, app_id, private_key_path, *, installation_id,
                              policy_app_id, release_app_id, release_installation_id):
    """Issue a graph token from a distinct installation with only read grants."""
    identities = (app_id, installation_id, policy_app_id, config.installation_id,
                  release_app_id, release_installation_id)
    if any(type(value) is not int or value < 1 for value in identities):
        raise HostError("Missing configured reader identity")
    if (app_id in (policy_app_id, release_app_id)
            or installation_id in (config.installation_id, release_installation_id)):
        raise HostError("Reader App and installation must be independent")
    app = GitHubClient(config.api_origin, app_jwt(str(app_id), private_key_path))
    app_info = app.get("/app")
    installation = app.get(f"/app/installations/{installation_id}")
    grants = {"actions": "read", "contents": "read", "metadata": "read"}
    if (not isinstance(app_info, dict) or type(app_info.get("id")) is not int
            or app_info["id"] != app_id or not isinstance(installation, dict)
            or type(installation.get("id")) is not int or installation["id"] != installation_id
            or type(installation.get("app_id")) is not int or installation["app_id"] != app_id
            or installation.get("permissions") != grants):
        raise HostError("Reader App identity or read-only installation grants unavailable")
    return _scoped_installation_client(config, app, installation_id,
                                       {"actions": "read", "contents": "read"})


def _scoped_installation_client(config, app, installation_id, permissions, *, opener=None):
    response = app.post(f"/app/installations/{installation_id}/access_tokens",
                        {"repository_ids": [config.repository_id], "permissions": permissions})
    if not isinstance(response, dict):
        raise HostError("Installation token unavailable")
    client = GitHubClient(config.api_origin, response.get("token", ""))
    if opener is not None:
        client.opener = opener
    with installation_token_lease(client, revoke_on_success=False):
        repositories = response.get("repositories")
        returned_permissions = response.get("permissions")
        if (not isinstance(repositories, list) or len(repositories) != 1
                or not isinstance(repositories[0], dict)
                or type(repositories[0].get("id")) is not int
                or repositories[0]["id"] != config.repository_id
                or not isinstance(returned_permissions, dict)
                or any(returned_permissions.get(key) != value for key, value in permissions.items())
                or set(returned_permissions) - (set(permissions) | {"metadata"})
                or ("metadata" in returned_permissions and returned_permissions["metadata"] != "read")):
            raise HostError("Installation token scope could not be verified")
    return client


class Store:
    """SQLite-backed queue and callback mutex on one host and persistent volume."""
    def __init__(self, path):
        self.path = os.path.abspath(os.fspath(path))
        self._validate_parent(self.path)
        self.lock_path = self.path + ".callback-lock"
        self._identity = self._validate_existing_file(self.path)
        self._lock_identity = self._validate_existing_file(self.lock_path)
        with closing(self._connect()) as db:
            self._require_adoption(db)

    @staticmethod
    def _validate_parent(path):
        try:
            parent = os.stat(os.path.dirname(path), follow_symlinks=False)
            if (not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.geteuid()
                    or parent.st_mode & 0o022):
                raise HostError("Delivery database directory must be owned by the host and not group/world writable")
        except OSError:
            raise HostError("Delivery database directory unavailable") from None

    @staticmethod
    def _no_follow():
        if not getattr(os, 'O_NOFOLLOW', 0):
            raise HostError("Safe queue file access unavailable")
        return os.O_NOFOLLOW

    @staticmethod
    def _validate_existing_file(path):
        try:
            fd = os.open(path, os.O_RDWR | Store._no_follow())
            with os.fdopen(fd, "rb") as file:
                info = os.fstat(file.fileno())
                if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                        or info.st_mode & 0o077 or info.st_nlink != 1):
                    raise HostError("Delivery database must be a private regular file")
                return info.st_dev, info.st_ino
        except OSError:
            raise HostError("Delivery database unavailable; offline review required") from None

    @staticmethod
    def _connect_path(path):
        # Never create a missing database as a side effect of a worker restart.
        return sqlite3.connect("file:" + quote(path, safe="/") + "?mode=rw", uri=True, timeout=30)

    @staticmethod
    def _require_adoption(db):
        try:
            objects = db.execute("SELECT type, name, sql FROM sqlite_master WHERE sql IS NOT NULL").fetchall()
            if set(objects) != {('table', 'deliveries', _DELIVERY_SCHEMA),
                               ('index', 'deliveries_target_status', _DELIVERY_INDEX),
                               ('table', 'queue_adoption', _ADOPTION_SCHEMA)}:
                raise HostError("Queue adoption unavailable; offline review required")
            rows = db.execute("SELECT singleton, version, origin FROM queue_adoption").fetchall()
            if rows not in ([(1, 1, 'fresh')], [(1, 1, 'reviewed_legacy')]):
                raise HostError("Queue adoption unavailable; offline review required")
        except sqlite3.DatabaseError:
            raise HostError("Queue adoption unavailable; offline review required") from None

    @classmethod
    def initialize_fresh_offline(cls, path, *, operator_attests_new_and_reviewed):
        """Explicitly initialize a new store; never infer genesis on restart."""
        if operator_attests_new_and_reviewed is not True:
            raise HostError("Explicit offline new-store review required")
        path = os.path.abspath(os.fspath(path))
        cls._validate_parent(path)
        # Preserve every existing database, journal, or lock for investigation.
        if any(os.path.lexists(path + suffix) for suffix in ('', '-wal', '-shm', '-journal', '.callback-lock')):
            raise HostError("Queue path or recovery files already exist")
        try:
            for target in (path, path + '.callback-lock'):
                fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_RDWR | cls._no_follow(), 0o600)
                os.close(fd)
            with closing(cls._connect_path(path)) as db, db:
                db.execute('BEGIN IMMEDIATE')
                db.execute(_DELIVERY_SCHEMA)
                db.execute(_DELIVERY_INDEX)
                db.execute(_ADOPTION_SCHEMA)
                db.execute("INSERT INTO queue_adoption VALUES (1, 1, 'fresh')")
        except (OSError, sqlite3.DatabaseError):
            # Do not delete partially created files or retry as fresh.
            raise HostError("Fresh queue initialization unavailable; offline review required") from None
        return cls(path)

    @classmethod
    @contextmanager
    def _offline_callback_lock(cls, path):
        identity = cls._validate_existing_file(path)
        with closing(cls._connect_path(path)) as lock:
            lock.execute('PRAGMA busy_timeout=0')
            try:
                lock.execute('BEGIN IMMEDIATE')
            except sqlite3.DatabaseError:
                raise HostError("Existing callback lock is busy or unavailable") from None
            try:
                yield identity
            finally:
                lock.rollback()

    @classmethod
    def adopt_legacy_offline(cls, path, *, operator_attests_stopped_and_drained):
        """Record an operator-reviewed legacy adoption without settling rows."""
        if operator_attests_stopped_and_drained is not True:
            raise HostError("Explicit offline legacy review and drain required")
        path = os.path.abspath(os.fspath(path))
        cls._validate_parent(path)
        database_identity = cls._validate_existing_file(path)
        if any(os.path.lexists(path + suffix) for suffix in ('-wal', '-shm', '-journal')):
            raise HostError("Queue recovery files require offline review")
        lock_path = path + '.callback-lock'
        if not os.path.lexists(lock_path):
            try:
                fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_RDWR | cls._no_follow(), 0o600)
                os.close(fd)
            except OSError:
                raise HostError("Queue lock unavailable for offline adoption") from None
        with cls._offline_callback_lock(lock_path) as lock_identity, closing(cls._connect_path(path)) as db, db:
            db.execute('PRAGMA busy_timeout=0')
            try:
                db.execute('BEGIN IMMEDIATE')
            except sqlite3.DatabaseError:
                raise HostError("Existing queue is busy or unavailable") from None
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='queue_adoption'").fetchone():
                raise HostError("Queue already has adoption metadata; offline review required")
            objects = set(db.execute("SELECT type, name, sql FROM sqlite_master WHERE sql IS NOT NULL").fetchall())
            old = {('table', 'deliveries', _LEGACY_DELIVERY_SCHEMA)}
            indexed = {('table', 'deliveries', _DELIVERY_SCHEMA),
                       ('index', 'deliveries_target_status', _DELIVERY_INDEX)}
            if objects not in (old, indexed):
                raise HostError("Unrecognized legacy queue schema")
            if objects == old:
                db.execute('ALTER TABLE deliveries ADD COLUMN target TEXT')
            cls._validate_delivery_records(db)
            if objects == old:
                db.execute(_DELIVERY_INDEX)
            db.execute(_ADOPTION_SCHEMA)
            db.execute("INSERT INTO queue_adoption VALUES (1, 1, 'reviewed_legacy')")
            if (cls._validate_existing_file(path) != database_identity
                    or cls._validate_existing_file(lock_path) != lock_identity):
                raise HostError("Queue files changed during offline adoption")
        return cls(path)

    def _connect(self, path=None):
        target = self.path if path is None else path
        if target == self.path:
            expected = self._identity
        elif target == self.lock_path:
            expected = self._lock_identity
        else:
            raise HostError("Invalid delivery database path")
        if self._validate_existing_file(target) != expected:
            raise HostError("Delivery database file was replaced")
        return self._connect_path(target)

    def enqueue(self, delivery, raw, signature, event, repository_id, run_id):
        if any(type(value) is not int or value < 1 for value in (repository_id, run_id)):
            raise HostError("Invalid callback target")
        # Conservatively quarantine the whole run: the GitHub callback is
        # addressed by run and environment, while environment IDs can change.
        target = json.dumps([repository_id, run_id], separators=(",", ":"))
        if len(target) > 128:
            raise HostError("Invalid callback target")
        digest = hashlib.sha256(raw).hexdigest()
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self._require_adoption(db)
            # Both keys are unique. A collision is a duplicate only when the
            # delivery ID, authenticated content and parsed target agree.
            # The transaction prevents a concurrent insert between this
            # comparison and insertion.
            existing = db.execute(
                "SELECT delivery, digest, body, signature, event, target FROM deliveries "
                "WHERE delivery=? OR digest=?", (delivery, digest)).fetchall()
            if existing:
                if len(existing) == 1 and existing[0] == (delivery, digest, raw, signature, event, target):
                    return False
                raise HostError("Conflicting delivery identity; offline review required")
            db.execute("INSERT INTO deliveries (delivery, digest, body, signature, event, status, target) "
                       "VALUES (?, ?, ?, ?, ?, 'queued', ?)",
                       (delivery, digest, raw, signature, event, target))
            return True

    @staticmethod
    def _validate_delivery_records(db):
        """Reject malformed persisted states and noncanonical run targets."""
        valid_states = {"queued", "processing", "needs_reconciliation",
                        "awaiting_reconciliation", "completed", "reconciled"}
        for status, target in db.execute("SELECT status, target FROM deliveries"):
            if not isinstance(status, str) or status not in valid_states:
                raise HostError("Delivery state is invalid; offline review required")
            # Null targets retain the conservative legacy quarantine behavior.
            if target is None:
                continue
            if not isinstance(target, str) or len(target) > 128:
                raise HostError("Delivery target is invalid; offline review required")
            try:
                identity = json.loads(target)
            except (ValueError, TypeError, RecursionError):
                raise HostError("Delivery target is invalid; offline review required") from None
            if (not isinstance(identity, list) or len(identity) != 2
                    or any(type(value) is not int or value < 1 for value in identity)
                    or json.dumps(identity, separators=(",", ":")) != target):
                raise HostError("Delivery target is invalid; offline review required")

    def claim(self):
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self._require_adoption(db)
            self._validate_delivery_records(db)
            # A policy installation token is scoped across repository runs.
            # An unresolved operation blocks all new claims in this store.
            if db.execute("SELECT 1 FROM deliveries WHERE status IN "
                          "('processing', 'needs_reconciliation', 'awaiting_reconciliation', 'completed') LIMIT 1").fetchone():
                return None
            if db.execute("SELECT 1 FROM deliveries WHERE target IS NULL AND "
                          "status IN ('queued', 'processing', 'needs_reconciliation', 'awaiting_reconciliation', 'completed', 'reconciled') LIMIT 1").fetchone():
                return None
            row = db.execute(
                "SELECT q.delivery, q.body, q.signature, q.event FROM deliveries AS q "
                "WHERE q.status='queued' AND NOT EXISTS "
                "(SELECT 1 FROM deliveries AS held WHERE held.target=q.target "
                "AND held.status IN ('processing', 'needs_reconciliation', 'awaiting_reconciliation', 'completed', 'reconciled')) "
                "ORDER BY q.rowid LIMIT 1").fetchone()
            if row:
                db.execute("UPDATE deliveries SET status='processing' WHERE delivery=?", (row[0],))
            return row

    def finish(self, delivery, status):
        if status not in ("awaiting_reconciliation", "needs_reconciliation"):
            raise HostError("Invalid delivery state")
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self._require_adoption(db)
            changed = db.execute("UPDATE deliveries SET status=? WHERE delivery=? AND status='processing'",
                                 (status, delivery)).rowcount
            if changed != 1:
                raise HostError("Delivery is not being processed")

    def reconcile(self, delivery):
        """Record reconciliation without reopening the callback target."""
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self._require_adoption(db)
            self._validate_delivery_records(db)
            changed = db.execute("UPDATE deliveries SET status='reconciled' WHERE delivery=? "
                                 "AND status IN ('needs_reconciliation', 'awaiting_reconciliation', 'completed') "
                                 "AND target IS NOT NULL", (delivery,)).rowcount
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
                 authorization_fence=None, cooperating_sequencer=None, *, token_authority=None):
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
        self.token_authority = token_authority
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
        except (OSError, sqlite3.Error, HostError):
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
            if not all(callable(value) for value in (self.operation_verifier, self.fence,
                                                     self.authorization_fence, self.token_authority)):
                raise HostError("Qualified operation verifier, fences and token authority are required")
            def authorize_and_callback():
                # The authority must reserve this immutable operation target
                # durably before token issuance and retain its barrier until an
                # independent settlement establishes token/request drainage.
                parsed = policy._parse_request(self.config, raw, signature, event, self.secret)
                target = (self.config.repository_id, self.config.installation_id,
                          self.config.environment_id, parsed['run_id'], delivery,
                          hashlib.sha256(raw).hexdigest())
                state = {'error': False}
                # Record body errors even if a defective external __exit__
                # suppresses them; never report a suppressed failure as success.
                with self.token_authority(target) as authority, policy._record_errors(state):
                    if authority.confirm(target) is not True:
                        raise HostError('Token authority unavailable')
                    client = self.client_factory()
                    with installation_token_lease(client):
                        if authority.confirm(target) is not True:
                            raise HostError('Token authority lost after issuance')
                        guarded_client = _AuthorityClient(client, authority, target)
                        result = policy.approve(self.config, raw, signature, event, self.secret, guarded_client,
                                                self.operation_verifier, self.store.callback_lock, self.fence,
                                                self.authorization_fence)
                    if authority.confirm(target) is not True:
                        raise HostError('Token authority lost after revocation')
                if state['error']:
                    raise HostError('Token authority suppressed a failure')
                if authority.confirm(target) is not True:
                    raise HostError('Token authority lost after exit')
                return result
            if self.cooperating_sequencer is None:
                authorize_and_callback()
            else:
                self.cooperating_sequencer.run('callback', authorize_and_callback)
        except Exception:
            # The callback may have succeeded before a network failure or process
            # interruption. Never automatically replay an ambiguous approval.
            self.store.finish(delivery, "needs_reconciliation")
            return True
        self.store.finish(delivery, "awaiting_reconciliation")
        return True
