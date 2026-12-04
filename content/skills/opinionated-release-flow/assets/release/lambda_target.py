"""Point-in-time Lambda target observations for a stage integration adapter.

The caller supplies reviewed policy, an authenticated AWS Lambda client, and a
trusted integration runner. This module does not establish the client's AWS
identity, IAM isolation, the runner's honesty, or global serving consistency.
In particular, executed-version values are evidence from the runner, not a
cryptographic statement about every request. No stage receipt is signed here.
"""

import base64
import binascii
import copy
from dataclasses import dataclass
import json
import math
import re
from typing import Optional


class TargetDenied(Exception):
    """The target, integration result, or observations were not trustworthy."""


@dataclass(frozen=True)
class TargetPolicy:
    """Host-configured target and expected SHA-256 of the inner deployment ZIP."""

    function_arn: str
    alias: str
    version: str
    bundle_sha256: str


@dataclass(frozen=True)
class IntegrationResult:
    """Trusted suite result: one executed version per successful invocation.

    The suite must invoke the configured alias and obtain each executed version
    from its authenticated provider response. A submitted JSON claim is not an
    integration runner. Failures or missing versions cannot be omitted.
    """

    success: bool
    executed_versions: tuple


@dataclass(frozen=True)
class TargetObservation:
    function_arn: str
    alias_arn: str
    alias_revision_id: str
    version: str
    bundle_sha256: str
    invocation_count: int
    configuration_revision_id: str
    runtime_version_arn: Optional[str]


_FUNCTION = re.compile(
    r"arn:(?:aws|aws-us-gov|aws-cn):lambda:[a-z0-9-]{1,40}:"
    r"[0-9]{12}:function:[A-Za-z0-9_-]{1,64}"
)
_ALIAS = re.compile(r"[A-Za-z0-9_-]{1,128}")
_VERSION = re.compile(r"[1-9][0-9]{0,19}")
_DIGEST = re.compile(r"[0-9a-f]{64}")
_REVISION = re.compile(r"[A-Za-z0-9_-]{1,128}")
_MAX_CONFIG_BYTES = 262144
_MAX_CONFIG_NODES = 10000


def _canonical_configuration(configuration):
    """Compare a bounded full configuration in memory, excluding transport metadata.

    The result may contain secret-valued environment fields. It is private
    process memory only and must never be logged, persisted, or placed in a
    receipt, including as an unkeyed digest that enables low-entropy guessing.
    """
    if type(configuration) is not dict:
        raise TargetDenied("Lambda configuration unavailable")
    value = {name: item for name, item in configuration.items() if name != 'ResponseMetadata'}
    budget = [0, 0]

    def walk(item, depth):
        budget[0] += 1
        if depth > 16 or budget[0] > _MAX_CONFIG_NODES:
            raise TargetDenied("Lambda configuration exceeds bounds")
        if type(item) is dict:
            if len(item) > 1024 or any(type(name) is not str for name in item):
                raise TargetDenied("Invalid Lambda configuration")
            for name, child in item.items():
                walk(name, depth + 1)
                walk(child, depth + 1)
        elif type(item) is list:
            if len(item) > 1024:
                raise TargetDenied("Lambda configuration exceeds bounds")
            for child in item:
                walk(child, depth + 1)
        elif type(item) is str:
            if len(item) > _MAX_CONFIG_BYTES:
                raise TargetDenied("Lambda configuration exceeds bounds")
            try:
                budget[1] += len(item.encode('utf-8'))
            except UnicodeError:
                raise TargetDenied("Invalid Lambda configuration") from None
        elif type(item) is int:
            if not -(1 << 63) <= item <= (1 << 63) - 1:
                raise TargetDenied("Invalid Lambda configuration")
        elif type(item) is float:
            if not math.isfinite(item):
                raise TargetDenied("Invalid Lambda configuration")
        elif item is not None and type(item) is not bool:
            raise TargetDenied("Invalid Lambda configuration")
        if budget[1] > _MAX_CONFIG_BYTES:
            raise TargetDenied("Lambda configuration exceeds bounds")

    walk(value, 0)
    try:
        encoded = json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(',', ':'),
                             allow_nan=False).encode('ascii')
    except (TypeError, ValueError, UnicodeError, RecursionError):
        raise TargetDenied("Invalid Lambda configuration") from None
    if len(encoded) > _MAX_CONFIG_BYTES:
        raise TargetDenied("Lambda configuration exceeds bounds")
    return encoded


def _validate_policy(policy):
    if (not isinstance(policy, TargetPolicy)
            or not isinstance(policy.function_arn, str)
            or not _FUNCTION.fullmatch(policy.function_arn)
            or not isinstance(policy.alias, str) or not _ALIAS.fullmatch(policy.alias)
            or policy.alias.isdecimal() or not isinstance(policy.version, str)
            or not _VERSION.fullmatch(policy.version) or not isinstance(policy.bundle_sha256, str)
            or not _DIGEST.fullmatch(policy.bundle_sha256)):
        raise TargetDenied("Invalid pinned Lambda target policy")


def _read(client, policy, verify_configuration):
    alias_arn = policy.function_arn + ':' + policy.alias
    alias = client.get_alias(FunctionName=policy.function_arn, Name=policy.alias)
    if not isinstance(alias, dict):
        raise TargetDenied("Lambda alias response unavailable")
    version, revision = alias.get('FunctionVersion'), alias.get('RevisionId')
    if (alias.get('AliasArn') != alias_arn or alias.get('Name') != policy.alias
            or version != policy.version
            or not isinstance(revision, str) or not _REVISION.fullmatch(revision)):
        raise TargetDenied("Lambda alias identity or version differs")
    routing = alias.get('RoutingConfig', {})
    if (not isinstance(routing, dict) or set(routing) - {'AdditionalVersionWeights'}
            or not isinstance(routing.get('AdditionalVersionWeights', {}), dict)
            or routing.get('AdditionalVersionWeights', {})):
        raise TargetDenied("Lambda alias has ambiguous or weighted routing")
    cfg = client.get_function_configuration(FunctionName=policy.function_arn, Qualifier=version)
    if (not isinstance(cfg, dict) or cfg.get('FunctionArn') != policy.function_arn + ':' + version
            or cfg.get('Version') != version or cfg.get('PackageType') != 'Zip'
            or cfg.get('State') != 'Active'
            or cfg.get('LastUpdateStatus') != 'Successful'
            or not all(isinstance(cfg.get(field), str) and cfg[field]
                       for field in ('Runtime', 'Handler', 'Role'))
            or not isinstance(cfg.get('RevisionId'), str)
            or not _REVISION.fullmatch(cfg['RevisionId'])):
        raise TargetDenied("Lambda version identity or status differs")
    digest = cfg.get('CodeSha256')
    if not isinstance(digest, str):
        raise TargetDenied("Lambda version digest unavailable")
    try:
        raw = base64.b64decode(digest, validate=True)
    except (binascii.Error, ValueError):
        raise TargetDenied("Lambda version digest invalid") from None
    if (len(raw) != 32 or base64.b64encode(raw).decode('ascii') != digest
            or raw.hex() != policy.bundle_sha256):
        raise TargetDenied("Lambda version digest differs from the deployment ZIP")
    runtime = cfg.get('RuntimeVersionConfig')
    if runtime is not None:
        if (type(runtime) is not dict or not isinstance(runtime.get('RuntimeVersionArn'), str)
                or not 1 <= len(runtime['RuntimeVersionArn']) <= 2048
                or not runtime['RuntimeVersionArn'].startswith('arn:')
                or any(not 32 < ord(char) < 127 for char in runtime['RuntimeVersionArn'])):
            raise TargetDenied("Lambda runtime version identity unavailable")
        runtime_arn = runtime['RuntimeVersionArn']
    else:
        runtime_arn = None
    canonical = _canonical_configuration(cfg)
    if verify_configuration(policy, copy.deepcopy(cfg)) is not True:
        raise TargetDenied("Lambda configuration is not independently verified")
    return alias_arn, revision, version, digest, cfg['RevisionId'], runtime_arn, canonical


def observe_stage_target(policy, client, integration, *, verify_configuration=None):
    """Observe exact alias and ZIP before and after a trusted integration suite.

    `client` must be an independently authenticated AWS client with read access
    to the pinned account and target. `integration(alias_arn, version)` must be
    a trusted suite adapter returning IntegrationResult for all invocations.
    ``verify_configuration(policy, response)`` must independently compare the
    exact authenticated configuration to host-pinned expectations, including
    role, runtime, handler, layers, environment, VPC, filesystems and any
    other execution-relevant fields. It must not log or retain raw secrets.
    Both complete configurations are compared in memory except transport-only
    ResponseMetadata; raw configuration and unkeyed secret-derived digests are
    not emitted. A callback returning True does not prove independent custody.
    The comparison is point-in-time and cannot rule out transient alias changes,
    later changes, managed-runtime updates, or alternate traffic paths.
    """
    _validate_policy(policy)
    if not callable(integration) or not callable(verify_configuration):
        raise TargetDenied("Trusted integration or configuration control unavailable")
    try:
        before = _read(client, policy, verify_configuration)
        result = integration(before[0], before[2])
        if (not isinstance(result, IntegrationResult) or result.success is not True
                or not isinstance(result.executed_versions, tuple)
                or not 1 <= len(result.executed_versions) <= 10000
                or any(type(value) is not str or value != before[2]
                       for value in result.executed_versions)):
            raise TargetDenied("Integration did not confirm the exact version")
        after = _read(client, policy, verify_configuration)
        if before != after:
            raise TargetDenied("Lambda target changed during integration")
        return TargetObservation(policy.function_arn, before[0], before[1], before[2],
                                 policy.bundle_sha256, len(result.executed_versions), before[4], before[5])
    except Exception:
        # AWS responses and trusted callbacks may contain secret-valued
        # configuration. Never include their exception details in tracebacks.
        # The traceback of the denial retains this frame: release references
        # to both complete configurations and any untrusted callback result.
        before = after = result = None
    # Raise outside the handler so the underlying exception is not retained in
    # __context__, even when a caller inspects exception objects directly.
    # The frame still references caller-owned client and callbacks; their state
    # and any traceback-local collection are the caller's responsibility.
    raise TargetDenied("Lambda target observation unavailable")
