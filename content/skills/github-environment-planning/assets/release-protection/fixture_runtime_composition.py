"""Explicit fixture runtime composition; no implicit deployment activation.

All inputs originate from a protected runtime, never request fields. This
module does not implement witness, verifier, credential or invocation fencing.
"""
from dataclasses import dataclass

import experimental_aws_ingress as ingress
import experimental_dynamodb_journal as dynamo
import experimental_repository_reservation as reservations
import experimental_request_binding as binding
import fixture_effect_broker as broker
import fixture_pending_observer as observer
import fixture_runtime
import fixture_runtime_ingress
import fixture_witnessed_journal as witness
import graph_evidence
import policy
import shared_fixture_journal


@dataclass(frozen=True)
class FixtureConfig:
    gateway: ingress.IngressConfig
    repository: binding.Repository
    policy: policy.Config
    graph: graph_evidence.GraphConfig
    apps: tuple
    table_arn: str
    table_id: str
    region: str
    incarnation: str
    witness_pins: witness.Pins
    readers: frozenset
    reservers: frozenset
    recovery_roles: frozenset
    operators: frozenset
    intake_role: str


@dataclass(frozen=True)
class FixtureDependencies:
    dynamo_client: object
    witness_adapter: object
    settlement_verifier: object
    app_jwt: object
    webhook_secret: bytes


class CompositionError(RuntimeError):
    pass


def compose(config, dependencies):
    """Construct a reviewed fixture handler, or fail without mutating state.

    Both provider adapters and all credentials must be separately qualified and
    supplied by trusted runtime wiring; raw DynamoDB alone is never a witness.
    """
    try:
        if (type(config) is not FixtureConfig or type(dependencies) is not FixtureDependencies
                or type(config.policy) is not policy.Config or type(config.graph) is not graph_evidence.GraphConfig
                or type(config.apps) is not tuple or type(config.witness_pins) is not witness.Pins
                or type(config.recovery_roles) is not frozenset or not config.recovery_roles
                or not callable(dependencies.settlement_verifier) or not callable(dependencies.app_jwt)
                or type(dependencies.webhook_secret) is not bytes or not dependencies.webhook_secret
                or config.gateway.role_ids != config.readers):
            raise CompositionError('Missing protected fixture dependencies')
        ingress._config(config.gateway)
        repo = binding._repository(config.repository)
        domain = reservations.domain_for_origin(config.policy.api_origin)
        pins = config.witness_pins
        if (pins.scope != f'{domain}:{repo.repository_id}' or pins.incarnation != config.incarnation
                or pins.journal_identity != f'{config.table_arn}#{config.table_id}'):
            raise CompositionError('Witness scope differs from journal')
        raw = dynamo.DynamoJournal(dependencies.dynamo_client, table_arn=config.table_arn,
            table_id=config.table_id, region=config.region, incarnation=config.incarnation,
            domain=domain, repository_id=repo.repository_id)
        durable = witness.WitnessedJournal(raw, dependencies.witness_adapter, pins)
        journal = shared_fixture_journal.SharedFixtureJournal(durable, repository=repo, apps=config.apps,
            origin=config.policy.api_origin, allowed_origins=frozenset({config.policy.api_origin}),
            repository_id=repo.repository_id, incarnation=config.incarnation, readers=config.readers,
            reservers=config.reservers, recovery_roles=config.recovery_roles,
            settlement_verifier=dependencies.settlement_verifier)
        # Read complete enrolled and witnessed history; never create a genesis.
        journal._shared_state()
        effect_broker = broker.FixtureEffectBroker(repo, config.apps, journal)
        rule = config.graph
        observation = observer.PublicFixtureObserver(observer.ObserverConfig(config.policy.api_origin,
            repo.owner, repo.name, repo.repository_id, config.policy.default_branch, rule.run_workflow_id,
            rule.workflow_path, rule.event, config.policy.environment_id, repo.environment,
            config.policy.installation_id))
        runtime = fixture_runtime.FixtureRuntime(journal, effect_broker,
            intake_principal=reservations.Principal(config.intake_role), policy_config=config.policy,
            graph_config=config.graph, webhook_secret=dependencies.webhook_secret, operators=config.operators,
            app_jwt=dependencies.app_jwt, verify_webhook_attempt=observation.verify_webhook_attempt,
            verify_pending=observation.verify_pending)
        return fixture_runtime_ingress.RuntimeIngress(config.gateway, runtime)
    except Exception:
        raise CompositionError('Fixture composition unavailable') from None


def make_handler(config, dependencies):
    """Return a named fixture handler after protected startup validation."""
    app = compose(config, dependencies)
    def fixture_handler(event, context):
        return app.handle(event)
    return fixture_handler


def lambda_handler(event, context):
    """The default deployment entrypoint is always disabled."""
    return ingress._response(503, '{"error":"operation unavailable"}')
