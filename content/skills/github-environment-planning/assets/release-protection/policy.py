"""Policy core for a GitHub App deployment protection rule.

The hosting application supplies the App authentication, durable per-deployment
lock, and independently verified operation evidence. No verifier means no grant.
"""
from dataclasses import dataclass
from contextlib import contextmanager
import hashlib
import hmac
import json
import re
from urllib.parse import urlsplit, quote


class Denied(Exception):
    """A protection request could not be authorized."""


@contextmanager
def _record_errors(state):
    """Record errors before an enclosing injected context can suppress them."""
    try:
        yield
    except BaseException:
        state["error"] = True
        raise


@dataclass(frozen=True)
class WorkflowRule:
    workflow_id: int
    path: str
    event: str
    operation: str


@dataclass(frozen=True)
class Config:
    owner: str
    repo: str
    repository_id: int
    installation_id: int
    default_branch: str
    environment_name: str
    environment_id: int
    opt_in_name: str
    rules: tuple
    api_origin: str = "https://api.github.com"


def _valid_config(config):
    if not all(
        isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_.-]+", value)
        for value in (config.owner, config.repo)
    ):
        raise Denied("Invalid configured repository")
    if not all(
        type(value) is int and value > 0
        for value in (config.repository_id, config.installation_id, config.environment_id)
    ):
        raise Denied("Invalid configured identity")
    if (not config.default_branch or not config.environment_name
            or not re.fullmatch(r"[A-Z][A-Z0-9_]*", config.opt_in_name)):
        raise Denied("Invalid configured branch, environment, or variable")
    if (not config.rules
            or len({rule.workflow_id for rule in config.rules}) != len(config.rules)
            or len({rule.operation for rule in config.rules}) != len(config.rules)):
        raise Denied("Missing or ambiguous workflow allowlist")
    for rule in config.rules:
        if (not isinstance(rule.workflow_id, int) or isinstance(rule.workflow_id, bool) or rule.workflow_id <= 0
                or not re.fullmatch(r"\.github/workflows/[A-Za-z0-9_.-]+\.ya?ml", rule.path)
                or rule.event not in ("push", "workflow_run")
                or rule.operation not in ("bootstrap", "rc_update", "stable_publish")
                or rule.event != {
                    "bootstrap": "push", "rc_update": "workflow_run", "stable_publish": "push"
                }.get(rule.operation)):
            raise Denied("Invalid workflow rule")
    origin = urlsplit(config.api_origin)
    if (origin.scheme != "https" or not origin.hostname or origin.username or origin.password
            or origin.query or origin.fragment or origin.path not in ("", "/api/v3")):
        raise Denied("Invalid configured GitHub API origin")


def _validate_signature(raw_body, signature, secret):
    if not isinstance(secret, bytes) or not secret or not isinstance(raw_body, bytes):
        raise Denied("Missing webhook secret or body")
    if (len(raw_body) > 1024 * 1024 or not isinstance(signature, str)
            or not re.fullmatch(r"sha256=[0-9a-f]{64}", signature)):
        raise Denied("Invalid webhook body or signature")
    expected = "sha256=" + hmac.new(secret, raw_body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise Denied("Invalid webhook signature")


def _parse_request(config, raw_body, signature, event, secret):
    _validate_signature(raw_body, signature, secret)
    if event != "deployment_protection_rule":
        raise Denied("Unexpected webhook event")
    try:
        payload = json.loads(raw_body)
        if payload["action"] != "requested" or payload["environment"] != config.environment_name:
            raise Denied("Wrong action or environment")
        if (type(payload["repository"]["id"]) is not int
                or payload["repository"]["id"] != config.repository_id
                or payload["repository"]["full_name"].lower() != f"{config.owner}/{config.repo}".lower()):
            raise Denied("Wrong repository")
        if type(payload["installation"]["id"]) is not int or payload["installation"]["id"] != config.installation_id:
            raise Denied("Wrong App installation")
        deployment_id = payload["deployment"]["id"]
        if not isinstance(deployment_id, int) or isinstance(deployment_id, bool) or deployment_id <= 0:
            raise Denied("Missing deployment identity")
        sha, ref, trigger = payload["sha"], payload["ref"], payload["event"]
        if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{40}", sha):
            raise Denied("Invalid workflow SHA")
        branch_ref = f"refs/heads/{config.default_branch}"
        if ref not in (config.default_branch, branch_ref):
            raise Denied("Workflow does not run on the protected default branch")
        callback = urlsplit(payload["deployment_callback_url"])
        configured = urlsplit(config.api_origin)
        if ((callback.scheme, callback.netloc) != (configured.scheme, configured.netloc)
                or callback.query or callback.fragment or callback.username or callback.password):
            raise Denied("Untrusted callback origin")
        prefix = f"{configured.path}/repos/{config.owner}/{config.repo}/actions/runs/"
        match = re.fullmatch(re.escape(prefix) + r"([1-9][0-9]*)/deployment_protection_rule", callback.path)
        if not match:
            raise Denied("Untrusted callback path")
        return {"run_id": int(match.group(1)), "deployment_id": deployment_id, "sha": sha,
                "ref": branch_ref, "webhook_ref": ref, "event": trigger}
    except (KeyError, TypeError, ValueError, UnicodeDecodeError) as error:
        raise Denied("Malformed protection webhook") from error


def _snapshot(config, request, github):
    prefix = f"/repos/{quote(config.owner, safe='')}/{quote(config.repo, safe='')}"
    repo = github.get(prefix)
    run = github.get(f"{prefix}/actions/runs/{request['run_id']}")
    variable = github.get(f"{prefix}/actions/variables/{config.opt_in_name}")
    environment = github.get(f"{prefix}/environments/{quote(config.environment_name, safe='')}")
    pending = github.get(f"{prefix}/actions/runs/{request['run_id']}/pending_deployments")
    deployment = github.get(f"{prefix}/deployments/{request['deployment_id']}")
    if (type(repo.get("id")) is not int or repo.get("id") != config.repository_id
            or repo.get("default_branch") != config.default_branch):
        raise Denied("Repository identity or default branch changed")
    if variable.get("name") != config.opt_in_name or variable.get("value") != "true":
        raise Denied("Repository opt-in is not enabled")
    if (type(environment.get("id")) is not int or environment.get("id") != config.environment_id
            or environment.get("name") != config.environment_name):
        raise Denied("Environment identity changed")
    if not isinstance(pending, list):
        raise Denied("Expected environment is not pending")
    matching = [item for item in pending if type(item.get("environment", {}).get("id")) is int
                and item.get("environment", {}).get("id") == config.environment_id
                and item.get("environment", {}).get("name") == config.environment_name]
    if len(matching) != 1:
        raise Denied("Expected environment is not pending")
    if (type(deployment.get("id")) is not int or deployment.get("id") != request["deployment_id"]
            or deployment.get("environment") != config.environment_name
            or deployment.get("sha") != request["sha"]):
        raise Denied("Deployment identity does not match webhook")
    if (type(run.get("id")) is not int or run.get("id") != request["run_id"] or run.get("head_sha") != request["sha"]
            or run.get("head_branch") != config.default_branch or run.get("event") != request["event"]
            or type(run.get("repository", {}).get("id")) is not int
            or run.get("repository", {}).get("id") != config.repository_id
            or type(run.get("head_repository", {}).get("id")) is not int
            or run.get("head_repository", {}).get("id") != config.repository_id
            or run.get("status") not in ("waiting", "in_progress")):
        raise Denied("Workflow run identity or status does not match")
    attempt = run.get("run_attempt")
    if not isinstance(attempt, int) or isinstance(attempt, bool) or attempt < 1:
        raise Denied("Missing current workflow attempt")
    rule = next((rule for rule in config.rules
                 if type(run.get("workflow_id")) is int and rule.workflow_id == run.get("workflow_id")), None)
    if rule is None or rule.event != request["event"] or run.get("path", "").split("@", 1)[0] != rule.path:
        raise Denied("Workflow is not authorized for this operation")
    workflow = github.get(f"{prefix}/actions/workflows/{rule.workflow_id}")
    if (type(workflow.get("id")) is not int or workflow.get("id") != rule.workflow_id
            or workflow.get("path") != rule.path or workflow.get("state") != "active"):
        raise Denied("Workflow identity is unavailable or changed")
    attempt_run = github.get(f"{prefix}/actions/runs/{request['run_id']}/attempts/{attempt}")
    for key in ("id", "workflow_id", "run_attempt", "head_sha", "event"):
        if attempt_run.get(key) != run.get(key):
            raise Denied("Workflow attempt changed")
    return {**request, "repository_id": config.repository_id, "installation_id": config.installation_id,
            "environment_id": config.environment_id, "environment_name": config.environment_name,
            "workflow_id": rule.workflow_id, "workflow_path": rule.path, "attempt": attempt,
            "operation": rule.operation}


def approve(config, raw_body, signature, event, secret, github, verify_operation, lock, fence=None,
            authorization_fence=None):
    """Check and approve a request with trusted, installation-scoped dependencies.

    github.get/post are authenticated API calls rooted at config.api_origin.
    verify_operation(snapshot, github) must independently establish operation and
    protection evidence, including the exact source branch for a bare webhook
    ref, and return True; lock(key) is a durable exclusive lock.
    fence(snapshot, github) must hold an independently enforced admission fence
    over the exact callback through completion; it yields an object exposing
    confirm(snapshot, github), returning True only for a still-valid fence.
    authorization_fence(request, github) must independently enforce ordering
    of all mutable authorization inputs, from before verification until the
    callback is settled. Its yielded confirm(snapshot, github) must return
    True only while that protection is held. On an uncertain callback it must
    preserve the control until reconciliation, including across process loss.
    Failed pre-callback checks raise Denied without sending an approval. A
    callback or cleanup failure is ambiguous and also raises Denied; reconcile
    GitHub before any retry because the callback may already have succeeded.
    """
    _valid_config(config)
    request = _parse_request(config, raw_body, signature, event, secret)
    if not all(callable(value) for value in (verify_operation, lock, fence, authorization_fence)):
        raise Denied("Independent verifier, durable lock, admission or authorization fence unavailable")
    prefix = f"/repos/{quote(config.owner, safe='')}/{quote(config.repo, safe='')}"
    callback_returned = False
    context_state = {"error": False}
    try:
        with lock((config.repository_id, request["run_id"], config.environment_id)), \
                _record_errors(context_state), authorization_fence(request, github) as authorization, \
                _record_errors(context_state):
            first = _snapshot(config, request, github)
            if authorization.confirm(first, github) is not True:
                raise Denied("Authorization change control is not verified")
            if verify_operation(first, github) is not True:
                raise Denied("Operation or independent protections not verified")
            with fence(first, github) as admission:
                if admission.confirm(first, github) is not True:
                    raise Denied("Admission fence is not verified")
                second = _snapshot(config, request, github)
                if first != second or verify_operation(second, github) is not True:
                    raise Denied("Authorization changed before callback")
                if admission.confirm(second, github) is not True:
                    raise Denied("Admission fence was lost before callback")
                if authorization.confirm(second, github) is not True:
                    raise Denied("Authorization change control was lost before callback")
                github.post(f"{prefix}/actions/runs/{request['run_id']}/deployment_protection_rule",
                            {"environment_name": config.environment_name, "state": "approved"})
                callback_returned = True
    except Denied:
        raise
    except Exception as error:
        raise Denied("Authoritative validation or callback unavailable") from error
    if context_state["error"] or not callback_returned:
        raise Denied("Control or callback outcome unavailable")
    return second
