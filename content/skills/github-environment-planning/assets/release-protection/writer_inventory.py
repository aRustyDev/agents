"""Read-only personal-repository drift observation; never an authorization fence."""
from dataclasses import dataclass
import hashlib
import re


UNKNOWN = ('installed_apps', 'personal_tokens_and_ssh_keys', 'oauth_authorizations',
           'github_platform_actors', 'workflow_runtime_and_credentials',
           'external_actors', 'branch_and_ruleset_protections', 'environment_protections',
           'repository_and_organization_variables', 'pull_request_reviews_and_release_evidence',
           'concurrent_changes')


@dataclass(frozen=True)
class Result:
    status: str
    unknown: tuple = UNKNOWN


@dataclass(frozen=True)
class Listing:
    """Trusted adapter's complete owner-visible result for a particular endpoint."""
    items: tuple
    complete: bool


@dataclass(frozen=True)
class Collaborator:
    id: int
    admin: bool
    maintain: bool
    push: bool
    triage: bool
    pull: bool


@dataclass(frozen=True)
class DeployKey:
    id: int
    read_only: bool


@dataclass(frozen=True)
class Workflow:
    id: int
    path: str
    state: str
    sha256: str


@dataclass(frozen=True)
class Manifest:
    repository_id: int
    owner_id: int
    default_branch: str
    collaborators: tuple
    deploy_keys: tuple
    workflows: tuple


def _positive(value):
    return type(value) is int and value > 0


def _branch(value):
    return isinstance(value, str) and bool(value) and len(value) <= 255


def _sha(value):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{40}', value) is not None


def _valid_manifest(m):
    if (not isinstance(m, Manifest) or not _positive(m.repository_id) or not _positive(m.owner_id)
            or not _branch(m.default_branch) or not isinstance(m.collaborators, tuple)
            or not isinstance(m.deploy_keys, tuple) or not isinstance(m.workflows, tuple)):
        return False
    for item in m.collaborators:
        if (not isinstance(item, Collaborator) or not _positive(item.id)
                or any(type(getattr(item, key)) is not bool for key in ('admin', 'maintain', 'push', 'triage', 'pull'))):
            return False
    owners = [item for item in m.collaborators if item.id == m.owner_id]
    if len(owners) != 1 or not (owners[0].admin and owners[0].push and owners[0].pull):
        return False
    for item in m.deploy_keys:
        if not isinstance(item, DeployKey) or not _positive(item.id) or type(item.read_only) is not bool:
            return False
    for item in m.workflows:
        if (not isinstance(item, Workflow) or not _positive(item.id)
                or not isinstance(item.path, str)
                or not re.fullmatch(r'\.github/workflows/[A-Za-z0-9_.-]+\.ya?ml', item.path)
                or item.state not in ('active', 'disabled_manually', 'disabled_inactivity', 'disabled_fork')
                or not isinstance(item.sha256, str) or not re.fullmatch(r'[0-9a-f]{64}', item.sha256)):
            return False
    for items in (m.collaborators, m.deploy_keys, m.workflows):
        ids = [item.id for item in items]
        if len(ids) != len(set(ids)):
            return False
    paths = [item.path for item in m.workflows]
    return len(paths) == len(set(paths))


def _listing(value):
    if not isinstance(value, Listing) or value.complete is not True or not isinstance(value.items, tuple):
        raise ValueError('Unavailable')
    return value.items


def _metadata(repo, m):
    if not isinstance(repo, dict):
        raise ValueError('Unavailable')
    owner = repo.get('owner')
    if not isinstance(owner, dict) or owner.get('type') != 'User' or not _positive(owner.get('id')):
        raise ValueError('Unavailable')
    if not _positive(repo.get('id')) or not _branch(repo.get('default_branch')):
        raise ValueError('Unavailable')
    return (repo['id'], owner['id'], repo['default_branch']) == (m.repository_id, m.owner_id, m.default_branch)


def observe(manifest, reader):
    """Compare visible facts; all account/platform/race coverage stays unknown.

    Reader is trusted code: it must authenticate as the configured owner,
    return complete owner-visible lists, and fetch exact immutable bytes. Never
    feed requester JSON, partial pages or unsigned self-assertions as this adapter.
    """
    try:
        if not _valid_manifest(manifest):
            return Result('unavailable')
        actor = reader.actor_id()
        if not _positive(actor) or actor != manifest.owner_id:
            return Result('unavailable')
        if not _metadata(reader.repository(), manifest):
            return Result('drift')
        first = reader.default_head(manifest.default_branch)
        if not _sha(first):
            return Result('unavailable')
        collaborators = _listing(reader.collaborators())
        keys = _listing(reader.deploy_keys())
        invitations = _listing(reader.invitations())
        workflows = _listing(reader.workflows())
        if any(not isinstance(x, Collaborator) or not _positive(x.id)
               or any(type(getattr(x, k)) is not bool for k in ('admin', 'maintain', 'push', 'triage', 'pull'))
               for x in collaborators):
            return Result('unavailable')
        owners = [x for x in collaborators if x.id == manifest.owner_id]
        if len(owners) != 1 or not (owners[0].admin and owners[0].push and owners[0].pull):
            return Result('unavailable')
        if any(not isinstance(x, DeployKey) or not _positive(x.id) or type(x.read_only) is not bool for x in keys):
            return Result('unavailable')
        if any(not _positive(x) for x in invitations):
            return Result('unavailable')
        if any(not isinstance(x, tuple) or len(x) != 3 or not _positive(x[0]) or not isinstance(x[1], str)
               or not re.fullmatch(r'\.github/workflows/[A-Za-z0-9_.-]+\.ya?ml', x[1])
               or x[2] not in ('active', 'disabled_manually', 'disabled_inactivity', 'disabled_fork') for x in workflows):
            # GitHub-generated dynamic workflows are intentionally unsupported.
            return Result('unavailable')
        for seq in (collaborators, keys):
            ids = [x.id for x in seq]
            if len(set(ids)) != len(ids):
                return Result('unavailable')
        if (len(set(invitations)) != len(invitations)
                or len({x[0] for x in workflows}) != len(workflows)
                or len({x[1] for x in workflows}) != len(workflows)):
            return Result('unavailable')
        observed = {(x[0], x[1], x[2]) for x in workflows}
        expected = {(x.id, x.path, x.state) for x in manifest.workflows}
        drift = bool(invitations) or set(collaborators) != set(manifest.collaborators) or set(keys) != set(manifest.deploy_keys)
        drift = drift or observed != expected
        if not drift:
            for workflow in manifest.workflows:
                data = reader.workflow_bytes(workflow.path, first)
                if not isinstance(data, bytes) or not 0 < len(data) <= 1024 * 1024:
                    return Result('unavailable')
                if hashlib.sha256(data).hexdigest() != workflow.sha256:
                    drift = True
        # Non-atomic endpoint observations are not a fence. A moved default
        # head, transfer, or changed owner invalidates this observation.
        if reader.default_head(manifest.default_branch) != first or not _metadata(reader.repository(), manifest):
            return Result('unavailable')
        return Result('drift' if drift else 'observed_match')
    except Exception:
        return Result('unavailable')
