"""Controller-mediated repository opt-in updates; not an authorization fence."""
from dataclasses import dataclass
import os
import re
from urllib.parse import urlsplit

import app_host
import writer_sequencer


class OptInWriterError(Exception):
    """The opt-in writer could not safely settle the requested update."""


@dataclass(frozen=True)
class WriterConfig:
    owner: str
    repo: str
    repository_id: int
    variable_name: str
    writer_app_id: int
    writer_installation_id: int
    policy_app_id: int
    policy_installation_id: int
    release_app_id: int
    release_installation_id: int
    api_origin: str = 'https://api.github.com'


def _validate(config):
    if not isinstance(config, WriterConfig):
        raise OptInWriterError('Invalid writer configuration')
    if not all(isinstance(v, str) and re.fullmatch(r'[A-Za-z0-9_.-]+', v)
               for v in (config.owner, config.repo)):
        raise OptInWriterError('Invalid repository configuration')
    if not isinstance(config.variable_name, str) or not re.fullmatch(r'[A-Z][A-Z0-9_]*', config.variable_name):
        raise OptInWriterError('Invalid variable configuration')
    apps = (config.writer_app_id, config.policy_app_id, config.release_app_id)
    installations = (config.writer_installation_id, config.policy_installation_id, config.release_installation_id)
    if (any(type(v) is not int or v < 1 for v in (config.repository_id, *apps, *installations))
            or len(set(apps)) != 3 or len(set(installations)) != 3):
        raise OptInWriterError('Writer, policy and release identities must be distinct')
    if not isinstance(config.api_origin, str):
        raise OptInWriterError('Invalid API origin')
    origin = urlsplit(config.api_origin)
    if (origin.scheme != 'https' or not origin.hostname or origin.username or origin.password
            or origin.query or origin.fragment or origin.path not in ('', '/api/v3')):
        raise OptInWriterError('Invalid API origin')


class OptInWriter:
    """Update a single repository variable through a cooperating sequencer.

    This does not constrain other GitHub writers. The sequencer and App key are
    trusted operator configuration, not data supplied by a workflow or webhook.
    """
    def __init__(self, config, private_key_path, sequencer):
        _validate(config)
        if not isinstance(sequencer, writer_sequencer.WriterSequencer):
            raise OptInWriterError('A cooperating writer sequencer is required')
        try:
            key_path = os.fspath(private_key_path)
        except TypeError:
            raise OptInWriterError('Invalid writer key path') from None
        if not isinstance(key_path, str) or not key_path:
            raise OptInWriterError('Invalid writer key path')
        self.config = config
        self.key_path = key_path
        self.sequencer = sequencer

    def _installation_client(self):
        cfg = self.config
        app = app_host.GitHubClient(cfg.api_origin, app_host.app_jwt(str(cfg.writer_app_id), self.key_path))
        identity = app.get('/app')
        installation = app.get(f'/app/installations/{cfg.writer_installation_id}')
        if (not isinstance(identity, dict) or type(identity.get('id')) is not int
                or identity['id'] != cfg.writer_app_id or not isinstance(installation, dict)
                or type(installation.get('id')) is not int or installation['id'] != cfg.writer_installation_id
                or type(installation.get('app_id')) is not int or installation['app_id'] != cfg.writer_app_id):
            raise OptInWriterError('Writer App identity unavailable')
        token = app.post(f'/app/installations/{cfg.writer_installation_id}/access_tokens',
                         {'repository_ids': [cfg.repository_id], 'permissions': {'actions_variables': 'write'}})
        if not isinstance(token, dict):
            raise OptInWriterError('Scoped writer token unavailable')
        client = app_host.GitHubClient(cfg.api_origin, token.get('token'))
        with app_host.installation_token_lease(client, revoke_on_success=False):
            repositories = token.get('repositories')
            if (not isinstance(repositories, list) or len(repositories) != 1 or not isinstance(repositories[0], dict)
                    or type(repositories[0].get('id')) is not int or repositories[0]['id'] != cfg.repository_id
                    or token.get('permissions') != {'metadata': 'read', 'actions_variables': 'write'}):
                raise OptInWriterError('Writer token scope unavailable')
        return client

    def _repository(self, client, prefix):
        cfg = self.config
        repo = client.get(prefix)
        if (not isinstance(repo, dict) or type(repo.get('id')) is not int or repo['id'] != cfg.repository_id
                or not isinstance(repo.get('full_name'), str)
                or repo['full_name'].lower() != f'{cfg.owner}/{cfg.repo}'.lower()):
            raise OptInWriterError('Repository identity unavailable')

    def set_enabled(self, enabled):
        """Update an existing exact opt-in variable; any API failure is uncertain."""
        if type(enabled) is not bool:
            raise OptInWriterError('Expected a Boolean opt-in value')
        cfg = self.config
        value = 'true' if enabled else 'false'
        prefix = f'/repos/{cfg.owner}/{cfg.repo}'
        path = f'{prefix}/actions/variables/{cfg.variable_name}'
        def action():
            client = self._installation_client()
            with app_host.installation_token_lease(client):
                self._repository(client, prefix)
                previous = client.get(path)
                if (not isinstance(previous, dict) or previous.get('name') != cfg.variable_name
                        or previous.get('value') not in ('true', 'false')):
                    raise OptInWriterError('Existing opt-in variable unavailable')
                client.patch_variable(path, {'value': value})
                self._repository(client, prefix)
                current = client.get(path)
                if not isinstance(current, dict) or current.get('name') != cfg.variable_name or current.get('value') != value:
                    raise OptInWriterError('Opt-in update could not be confirmed')
        try:
            self.sequencer.run('mutation', action)
        except Exception:
            # Do not propagate provider errors that might contain credentials.
            raise OptInWriterError('Opt-in update unavailable; inspect sequencer state') from None

    def run_callback(self, action):
        """Order a cooperating, independently authorized callback with writes."""
        try:
            return self.sequencer.run('callback', action)
        except Exception:
            raise OptInWriterError('Callback unavailable; inspect sequencer state') from None
