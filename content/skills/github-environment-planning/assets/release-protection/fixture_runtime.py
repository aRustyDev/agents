"""Coordinate the shared fixture journal and scoped GitHub broker."""

from dataclasses import asdict, dataclass
import hashlib

import experimental_checkpoint
import fixture_effect_broker as effects
import fixture_opt_in_writer
import fixture_release_intake
import graph_evidence
import inbox_transitions as inbox


class FixtureRuntimeError(Exception):
    """Fixture operation denied or its outcome requires journal inspection."""


@dataclass(frozen=True)
class PendingRejection:
    repository_id: int
    environment_id: int
    environment: str
    installation_id: int
    run_id: int
    attempt: int
    deployment_id: int
    protected_job_id: int
    protected_check_run_id: int
    workflow_id: int
    source_sha: str
    delivery_digest: str


def effect_id(reservation, purpose):
    data = effects._canonical([reservation.origin, reservation.repository_id,
                               reservation.operation_id, reservation.generation, purpose])
    return hashlib.sha256(data).hexdigest()[:32]


class FixtureRuntime:
    """Execute only fixture rejection and opt-in under authenticated roles."""

    def __init__(self, journal, broker, *, intake_principal, policy_config, graph_config, webhook_secret,
                 operators, app_jwt, verify_webhook_attempt, verify_pending, **intake_options):
        if (type(broker) is not effects.FixtureEffectBroker
                or journal is not broker._authority
                or journal._repo != broker._repo
                or journal._apps != frozenset(broker._apps)
                or type(operators) is not frozenset or not operators
                or not operators <= journal._reservers
                or not callable(app_jwt) or not callable(verify_pending)):
            raise FixtureRuntimeError('Invalid fixture runtime configuration')
        journal._authorize(intake_principal, journal._reservers)
        self._journal, self._broker, self._operators = journal, broker, operators
        self._app_jwt, self._verify_pending = app_jwt, verify_pending
        self._apps = {app.role: app for app in broker._apps}

        def graph_reader(reservation):
            return broker.graph_reader(reservation, app_jwt(self._apps['graph_reader']),
                graph_config.workflow_path, max_jobs=len(graph_config.expected_job_names))

        self.intake = fixture_release_intake.FixtureIntake(journal, intake_principal, policy_config,
            graph_config, webhook_secret, verify_webhook_attempt=verify_webhook_attempt,
            open_graph_reader=graph_reader, **intake_options)

    def set_opt_in(self, principal, request, enabled):
        try:
            self._journal._authorize(principal, self._operators)
            if type(enabled) is not bool:
                raise FixtureRuntimeError('Invalid opt-in value')
            writer = self._apps['writer']
            reservation = self._journal.reserve_writer(principal, request)
            tool = fixture_opt_in_writer.FixtureOptInWriter(self._broker, writer)
            observation = tool.set_enabled(reservation, enabled, self._app_jwt(writer),
                mint_id=effect_id(reservation, 'writer-mint'),
                write_id=effect_id(reservation, 'writer-patch'),
                revoke_id=effect_id(reservation, 'writer-revoke'))
            return reservation, observation
        except Exception:
            raise FixtureRuntimeError('Fixture opt-in outcome requires inspection') from None

    def _release(self, operation_id, delivery_id):
        revision, _, active, slot, projection, _, unresolved = self._journal._shared_state()
        if (active is None or slot != 'release' or active['request_id'] != operation_id
                or projection.active is None or unresolved is not None):
            raise FixtureRuntimeError('No matching release reservation')
        run = next((record for record in projection.runs if record.key == projection.active), None)
        delivery = next((item for item in run.webhooks if item.delivery_id == delivery_id), None) if run else None
        if (delivery is None or run.identity is None or run.expired or run.tombstone
                or run.identity_authorization_epoch != projection.authorization_epoch):
            raise FixtureRuntimeError('No matching preflight and delivery')
        return revision, active, projection, run, delivery

    def _observe_time(self, principal, revision, key):
        event = inbox.Event('observe', key, self.intake._now())
        return self._journal.append_inbox(principal, event, revision)

    def reject(self, principal, operation_id, delivery_id):
        """Send a reject callback for the existing preflight and delivery."""
        try:
            self._journal._authorize(principal, self._operators)
            revision, _, _, run, _ = self._release(operation_id, delivery_id)
            self._observe_time(principal, revision, run.key)
            _, active, _, run, _ = self._release(operation_id, delivery_id)
            reservation = effects.Reservation(self._journal.origin, self._journal.repository_id,
                                              operation_id, active['expected_revision'])
            app = self._apps['policy']
            lease = self._broker.mint(reservation, effect_id(reservation, 'policy-mint'),
                                      app, self._app_jwt(app))
            try:
                return self._reject_bound(principal, reservation, delivery_id, lease, run)
            finally:
                self._broker.revoke(lease, effect_id(reservation, 'policy-revoke'))
        except Exception:
            raise FixtureRuntimeError('Fixture rejection outcome requires inspection') from None

    def _reject_bound(self, principal, reservation, delivery_id, lease, run):
        cfg, graph_cfg = self.intake._policy, self.intake._graph
        key, identity = run.key, run.identity
        listing = self._broker.list_attempt_jobs(lease, key.run_id, key.attempt,
                                                 max_jobs=len(graph_cfg.expected_job_names))
        job_id = graph_evidence.verify_listing(graph_cfg, listing, key.run_id, key.attempt,
            identity.check_run_id, identity.sha, require_all=True, expected_preflight_job_id=identity.job_id)
        job = next(item for item in listing.jobs if item['id'] == job_id)
        check_run = int(job['check_run_url'].rsplit('/', 1)[1])
        revision, active, projection, current, delivery = self._release(reservation.operation_id, delivery_id)
        if active['expected_revision'] != reservation.generation or current != run:
            raise FixtureRuntimeError('Release changed during observation')
        candidate = PendingRejection(cfg.repository_id, cfg.environment_id, cfg.environment_name, cfg.installation_id,
            key.run_id, key.attempt, delivery.deployment_id, job_id, check_run, identity.workflow_id, identity.sha,
            delivery.payload_digest)
        observed = self._verify_pending(candidate)
        if (type(observed) is not PendingRejection
                or effects._canonical(asdict(observed)) != effects._canonical(asdict(candidate))):
            raise FixtureRuntimeError('Pending deployment evidence does not match')
        revision = self._observe_time(principal, revision, key)
        bind = inbox.Event('bind', key, self.intake._now(), binding=inbox.Binding(job_id, check_run,
            delivery.deployment_id), expected_epoch=reservation.generation,
            expected_authorization_epoch=projection.authorization_epoch)
        revision = self._journal.append_inbox(principal, bind, revision)
        self._observe_time(principal, revision, key)
        target = experimental_checkpoint.Target('callback', cfg.repository_id, cfg.environment_name, 'reject',
                                                key.run_id, key.attempt, delivery.deployment_id, job_id)
        self._broker.write(lease, effect_id(reservation, 'policy-reject'), target)
        return reservation, candidate
