"""Pure inbox projection; this is neither authentication nor a durable fence.

Only authenticated observations may be journaled. The adapter must serialize
these events with the *same* authoritative slot as all external effects, and
commit reservation and intake atomically before changing queue/evidence state.
"""
from __future__ import annotations
from dataclasses import asdict, dataclass, replace
import re


class Denied(ValueError):
    pass


def positive(v):
    return type(v) is int and v > 0


@dataclass(frozen=True, order=True)
class RunKey:
    run_id: int
    attempt: int

    def __post_init__(self):
        if not positive(self.run_id) or not positive(self.attempt):
            raise Denied('Invalid run')


@dataclass(frozen=True)
class Identity:
    workflow_id: int
    workflow_path: str
    sha: str
    ref: str
    event: str
    job_id: int
    check_run_id: int
    expires: int
    graph_digest: str

    def __post_init__(self):
        if (not all(positive(v) for v in (self.workflow_id, self.job_id, self.check_run_id, self.expires))
                or not all(isinstance(v, str) and v for v in (self.workflow_path, self.sha, self.ref, self.event))
                or not digest(self.graph_digest)):
            raise Denied('Invalid identity')


def digest(value):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value) is not None


@dataclass(frozen=True)
class Webhook:
    delivery_id: str
    payload_digest: str
    deployment_id: int

    def __post_init__(self):
        if (not isinstance(self.delivery_id, str)
                or not re.fullmatch(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}', self.delivery_id)
                or not digest(self.payload_digest) or not positive(self.deployment_id)):
            raise Denied('Invalid webhook observation')


@dataclass(frozen=True)
class Binding:
    job_id: int
    check_run_id: int
    deployment_id: int

    def __post_init__(self):
        if not all(positive(v) for v in (self.job_id, self.check_run_id, self.deployment_id)):
            raise Denied('Invalid binding')


@dataclass(frozen=True)
class Run:
    key: RunKey
    identity: Identity | None = None
    binding: Binding | None = None
    expired: bool = False
    tombstone: bool = False
    webhooks: tuple[Webhook, ...] = ()
    identity_authorization_epoch: int | None = None


@dataclass(frozen=True)
class State:
    runs: tuple[Run, ...] = ()
    active: RunKey | None = None
    epoch: int = 0
    watermark: int = 0
    authorization_epoch: int = 0


@dataclass(frozen=True)
class Event:
    kind: str
    key: RunKey
    now: int
    identity: Identity | None = None
    binding: Binding | None = None
    reader_settled: bool = False
    expected_epoch: int | None = None
    webhook: Webhook | None = None
    expected_authorization_epoch: int | None = None


def encode_event(event):
    """Return a strict, JSON-compatible journal kind and payload."""
    if not isinstance(event, Event) or not isinstance(event.key, RunKey):
        raise Denied('Invalid event')
    if type(event.now) is not int or event.now < 0:
        raise Denied('Invalid observation')
    payload = {'run_id': event.key.run_id, 'attempt': event.key.attempt, 'now': event.now}
    if event.kind == 'preflight' and isinstance(event.identity, Identity):
        payload['identity'] = asdict(event.identity)
    elif event.kind == 'webhook' and isinstance(event.webhook, Webhook):
        payload['webhook'] = asdict(event.webhook)
    elif event.kind == 'bind' and isinstance(event.binding, Binding):
        payload['binding'] = asdict(event.binding)
    elif event.kind in ('park', 'resolve') and positive(event.expected_epoch):
        payload['expected_epoch'] = event.expected_epoch
        if event.kind == 'park' and event.reader_settled is True:
            payload['reader_settled'] = True
        elif event.kind == 'park':
            raise Denied('Reader has not settled')
    elif event.kind == 'writer_update' and type(event.expected_authorization_epoch) is int and event.expected_authorization_epoch >= 0:
        payload['expected_authorization_epoch'] = event.expected_authorization_epoch
    elif event.kind not in ('observe', 'reserve'):
        raise Denied('Invalid event')
    if event.kind in ('preflight', 'bind'):
        if (not positive(event.expected_epoch) or type(event.expected_authorization_epoch) is not int
                or event.expected_authorization_epoch < 0):
            raise Denied('Invalid observation generation')
        payload['expected_epoch'] = event.expected_epoch
        payload['expected_authorization_epoch'] = event.expected_authorization_epoch
    # Disallow silent loss of fields: one event has exactly one canonical shape.
    if (event.identity is not None) != (event.kind == 'preflight') or (event.binding is not None) != (event.kind == 'bind'):
        raise Denied('Unexpected event field')
    if (event.expected_epoch is not None) != (event.kind in ('park', 'resolve', 'preflight', 'bind')):
        raise Denied('Unexpected epoch')
    if (event.webhook is not None) != (event.kind == 'webhook'):
        raise Denied('Unexpected webhook')
    if (event.expected_authorization_epoch is not None) != (event.kind in ('writer_update', 'preflight', 'bind')):
        raise Denied('Unexpected authorization epoch')
    if type(event.reader_settled) is not bool or event.reader_settled != (event.kind == 'park'):
        raise Denied('Unexpected settlement')
    return event.kind, payload


def decode_event(kind, payload):
    """Decode only canonical typed events; reject unknown or extra fields."""
    if not isinstance(payload, dict):
        raise Denied('Invalid payload')
    expected = {'run_id', 'attempt', 'now'}
    expected |= {'preflight': {'identity', 'expected_epoch', 'expected_authorization_epoch'}, 'webhook': {'webhook'},
                 'bind': {'binding', 'expected_epoch', 'expected_authorization_epoch'},
                 'park': {'expected_epoch', 'reader_settled'},
                 'resolve': {'expected_epoch'}, 'writer_update': {'expected_authorization_epoch'}}.get(kind, set())
    if kind not in ('observe', 'reserve', 'preflight', 'webhook', 'bind', 'park', 'resolve', 'writer_update') or set(payload) != expected:
        raise Denied('Invalid event schema')
    try:
        identity = Identity(**payload['identity']) if kind == 'preflight' else None
        binding = Binding(**payload['binding']) if kind == 'bind' else None
        webhook = Webhook(**payload['webhook']) if kind == 'webhook' else None
        event = Event(kind, RunKey(payload['run_id'], payload['attempt']), payload['now'], identity, binding,
                      payload.get('reader_settled', False), payload.get('expected_epoch'), webhook,
                      payload.get('expected_authorization_epoch'))
        if encode_event(event) != (kind, payload):
            raise Denied('Noncanonical event')
        return event
    except (TypeError, KeyError) as exc:
        raise Denied('Invalid event payload') from exc


def apply(state, event):
    """Replay a verified event without I/O, clock reads, or external effects.

    `reader_settled` represents an independently qualified settlement, not a
    caller assertion from a request. On denial the input state is untouched.
    Before attempting a potentially rejected transition, the adapter must
    commit an ``observe`` event, including when validation later fails.
    """
    if not isinstance(state, State) or not isinstance(event, Event) or not isinstance(event.key, RunKey):
        raise Denied('Invalid event')
    if type(event.now) is not int or event.now < 0 or type(event.reader_settled) is not bool:
        raise Denied('Invalid observation')
    encode_event(event)
    watermark = max(state.watermark, event.now)
    runs = tuple(replace(r, expired=True) if r.identity and r.identity.expires <= watermark else r for r in state.runs)
    state = replace(state, watermark=watermark, runs=runs)
    if event.kind == 'observe':
        return state
    if event.kind == 'writer_update':
        if state.active is not None or event.expected_authorization_epoch != state.authorization_epoch:
            raise Denied('Writer update is stale or scope occupied')
        return replace(state, authorization_epoch=state.authorization_epoch + 1)
    run = next((r for r in runs if r.key == event.key), None)
    def put(item):
        return replace(state, runs=tuple(r for r in state.runs if r.key != item.key) + (item,))
    if event.kind == 'reserve':
        if any(r.key.run_id == event.key.run_id and r.tombstone for r in runs):
            raise Denied('Run resolved')
        if state.active is not None and state.active != event.key:
            raise Denied('Scope occupied')
        if run is None:
            state = put(Run(event.key))
        return replace(state, active=event.key, epoch=state.epoch + 1) if state.active is None else state
    if event.kind == 'webhook':
        if any(r.key.run_id == event.key.run_id and r.tombstone for r in runs):
            raise Denied('Run resolved')
        if run is None:
            run = Run(event.key)
        observation = event.webhook
        for existing in runs:
            for old in existing.webhooks:
                if (old.delivery_id == observation.delivery_id
                        or old.payload_digest == observation.payload_digest):
                    if existing.key == run.key and old == observation:
                        return state
                    raise Denied('Conflicting delivery')
        if any(old.deployment_id != observation.deployment_id for old in run.webhooks):
            raise Denied('Conflicting signed deployment')
        return put(replace(run, webhooks=run.webhooks + (observation,)))
    if run is None or state.active != event.key or run.tombstone:
        raise Denied('No active reservation')
    if event.kind in ('preflight', 'bind') and (event.expected_epoch != state.epoch
                                                 or event.expected_authorization_epoch != state.authorization_epoch):
        raise Denied('Stale observation generation')
    if event.kind == 'preflight':
        if event.key.attempt != 1:
            raise Denied('Preflight requires first attempt')
        if not isinstance(event.identity, Identity):
            raise Denied('Invalid identity')
        if run.identity is not None:
            if (run.identity != event.identity or run.expired
                    or run.identity_authorization_epoch != state.authorization_epoch):
                raise Denied('Conflicting or expired identity')
            return state
        if event.identity.expires <= watermark:
            raise Denied('Expired identity')
        return put(replace(run, identity=event.identity, identity_authorization_epoch=state.authorization_epoch))
    if event.kind == 'bind':
        if (not isinstance(event.binding, Binding) or run.identity is None or run.expired
                or run.identity_authorization_epoch != state.authorization_epoch or not run.webhooks
                or any(w.deployment_id != event.binding.deployment_id for w in run.webhooks)):
            raise Denied('No usable preflight')
        if run.binding is not None and run.binding != event.binding:
            raise Denied('Conflicting binding')
        return put(replace(run, binding=event.binding))
    if event.kind == 'park':
        if not event.reader_settled or event.expected_epoch != state.epoch:
            raise Denied('Reader has not settled')
        return replace(state, active=None, epoch=state.epoch + 1)
    if event.kind == 'resolve':
        if event.expected_epoch != state.epoch:
            raise Denied('Stale reservation')
        return replace(put(replace(run, tombstone=True)), active=None, epoch=state.epoch + 1)
    raise Denied('Unknown event')
