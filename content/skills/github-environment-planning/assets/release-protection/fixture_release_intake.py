"""Authenticate release intake for the private shared fixture journal."""

import hashlib
import re
import time
from dataclasses import dataclass

import app_host
import experimental_repository_reservation as reservations
import graph_evidence
import inbox_transitions as inbox
import oidc_validator
import policy


class IntakeError(RuntimeError):
    """Intake was denied or the journal outcome needs inspection."""


@dataclass(frozen=True)
class VerifiedAttempt:
    """Independent observation pairing a deployment with its run attempt."""

    repository_id: int
    run_id: int
    attempt: int
    deployment_id: int
    sha: str
    ref: str
    event: str


class FixtureIntake:
    """Trusted adapters supply attempt proof and a reservation-bound reader.

    The attempt verifier checks existing observer evidence without issuing
    credentials or modifying GitHub. A reader may mint only after reservation.
    Pin the same reviewed repository, environment, Apps, and workflow config
    for the journal incarnation. Configuration changes require new enrollment
    and independent reconciliation of the old incarnation.
    """

    def __init__(self, journal, principal, policy_config, graph_config, webhook_secret, *,
                 verify_webhook_attempt, open_graph_reader, oidc=None, clock=time.time):
        policy._valid_config(policy_config)
        repository = journal._repo
        if (type(graph_config) is not graph_evidence.GraphConfig
                or graph_config.repository_id != policy_config.repository_id
                or journal.repository_id != policy_config.repository_id
                or graph_config.api_origin != policy_config.api_origin or journal.origin != policy_config.api_origin
                or (repository.owner, repository.name, repository.environment, repository.variable)
                   != (policy_config.owner, policy_config.repo, policy_config.environment_name, policy_config.opt_in_name)
                or not any(app.role == 'policy' and app.installation_id == policy_config.installation_id
                           for app in journal._apps)
                or graph_config.default_ref != 'refs/heads/' + policy_config.default_branch
                or graph_config.workflow_ref != f'{policy_config.owner}/{policy_config.repo}/'
                                                f'{graph_config.workflow_path}@{graph_config.default_ref}'
                or not any((rule.workflow_id, rule.path, rule.event)
                           == (graph_config.run_workflow_id, graph_config.workflow_path, graph_config.event)
                           for rule in policy_config.rules)
                or type(webhook_secret) is not bytes or not webhook_secret
                or not callable(verify_webhook_attempt) or not callable(open_graph_reader)):
            raise IntakeError('Invalid fixture intake configuration')
        self._journal, self._principal = journal, principal
        self._policy, self._graph, self._secret = policy_config, graph_config, webhook_secret
        self._verify_webhook_attempt, self._open_graph_reader = verify_webhook_attempt, open_graph_reader
        self._oidc = oidc if oidc is not None else oidc_validator.GitHubOIDCValidator(graph_config.audience)
        self._clock = clock

    def _now(self):
        value = self._clock()
        if type(value) not in (int, float) or not 0 < value < 2**63:
            raise IntakeError('Fixture clock unavailable')
        return int(value)

    def webhook(self, delivery_id, body, signature, event):
        """Record signed inbox intake after exact attempt proof succeeds."""
        try:
            if type(body) is not bytes or not 0 < len(body) <= app_host.MAX_BODY:
                raise IntakeError('Invalid webhook body')
            signed = policy._parse_request(self._policy, body, signature, event, self._secret)
            expected = VerifiedAttempt(self._policy.repository_id, signed['run_id'], 1,
                signed['deployment_id'], signed['sha'], signed['ref'], signed['event'])
            proof = self._verify_webhook_attempt(expected)
            if (type(proof) is not VerifiedAttempt
                    or any(type(value) is not int for value in
                           (proof.repository_id, proof.run_id, proof.attempt, proof.deployment_id))
                    or proof != expected):
                raise IntakeError('Webhook attempt proof unavailable')
            observed = inbox.Event('webhook', inbox.RunKey(expected.run_id, expected.attempt), self._now(),
                webhook=inbox.Webhook(delivery_id, hashlib.sha256(body).hexdigest(), expected.deployment_id))
            revision = self._journal.status(self._principal)['revision']
            return self._journal.append_inbox(self._principal, observed, revision)
        except Exception:
            raise IntakeError('Fixture webhook unavailable') from None

    def preflight(self, token, request_id):
        """Reserve before reading the graph. Return the still-held reservation."""
        try:
            if type(token) is not str or not 0 < len(token) <= 32768:
                raise IntakeError('Invalid preflight credential')
            cfg = self._graph
            claims = self._oidc(token, oidc_validator.ISSUER, cfg.audience)
            run_id = claims.get('run_id')
            if type(run_id) is not str or not re.fullmatch(r'[1-9][0-9]{0,18}', run_id):
                raise IntakeError('Invalid run claim')
            snapshot = {'repository_id': cfg.repository_id, 'workflow_id': cfg.run_workflow_id,
                        'workflow_path': cfg.workflow_path, 'run_id': int(run_id), 'attempt': 1,
                        'sha': claims.get('sha'), 'ref': cfg.default_ref, 'event': cfg.event}

            def verified_claims(*_):
                return claims

            authentication = graph_evidence.GraphEvidence(cfg, verified_claims, lambda *_: None,
                                                          lambda *_: None, self._now)
            authentication._verify_claims(token, snapshot)
            key = inbox.RunKey(int(run_id), 1)
            revision, _, _, _, projection, _, _ = self._journal._shared_state()
            request = reservations.ReserveRequest(request_id, revision)
            reservation = self._journal.reserve_release(self._principal, request,
                                                       inbox.Event('reserve', key, self._now()))
            with self._open_graph_reader(reservation) as reader:
                digest = None

                def read_workflow(path, sha):
                    nonlocal digest
                    data = reader.read_workflow(path, sha)
                    if type(data) is bytes:
                        digest = hashlib.sha256(data).hexdigest()
                    return data

                graph = graph_evidence.GraphEvidence(cfg, verified_claims, reader.list_jobs, read_workflow, self._now)
                job_id = graph.verify_preflight_job(token, snapshot)
                if job_id is None:
                    raise IntakeError('Workflow graph unavailable')
            observation = inbox.Identity(cfg.run_workflow_id, cfg.workflow_path, claims['sha'],
                cfg.default_ref, cfg.event, job_id, int(claims['check_run_id']), claims['exp'], digest)
            observed = inbox.Event('preflight', key, self._now(), identity=observation,
                expected_epoch=reservation.generation, expected_authorization_epoch=projection.authorization_epoch)
            revision = self._journal.status(self._principal)['revision']
            self._journal.append_inbox(self._principal, observed, revision)
            return reservation
        except Exception:
            raise IntakeError('Fixture preflight unavailable') from None
