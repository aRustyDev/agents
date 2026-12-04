"""Pure inbox projection; this is neither authentication nor a durable fence.

Only authenticated observations may be journaled. The adapter must serialize
these events with the *same* authoritative slot as all external effects, and
commit reservation and intake atomically before changing queue/evidence state.
"""
from __future__ import annotations
from dataclasses import dataclass, replace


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

    def __post_init__(self):
        if (not all(positive(v) for v in (self.workflow_id, self.job_id, self.check_run_id, self.expires))
                or not all(isinstance(v, str) and v for v in (self.workflow_path, self.sha, self.ref, self.event))):
            raise Denied('Invalid identity')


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


@dataclass(frozen=True)
class State:
    runs: tuple[Run, ...] = ()
    active: RunKey | None = None
    epoch: int = 0
    watermark: int = 0


@dataclass(frozen=True)
class Event:
    kind: str
    key: RunKey
    now: int
    identity: Identity | None = None
    binding: Binding | None = None
    reader_settled: bool = False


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
    watermark = max(state.watermark, event.now)
    runs = tuple(replace(r, expired=True) if r.identity and r.identity.expires <= watermark else r for r in state.runs)
    state = replace(state, watermark=watermark, runs=runs)
    if event.kind == 'observe':
        return state
    run = next((r for r in runs if r.key == event.key), None)
    def put(item):
        return replace(state, runs=tuple(r for r in state.runs if r.key != item.key) + (item,))
    if event.kind == 'reserve':
        if run and run.tombstone:
            raise Denied('Run resolved')
        if state.active is not None and state.active != event.key:
            raise Denied('Scope occupied')
        if run is None:
            state = put(Run(event.key))
        return replace(state, active=event.key, epoch=state.epoch + 1) if state.active is None else state
    if run is None or state.active != event.key or run.tombstone:
        raise Denied('No active reservation')
    if event.kind == 'preflight':
        if not isinstance(event.identity, Identity):
            raise Denied('Invalid identity')
        if run.identity is not None:
            if run.identity != event.identity or run.expired:
                raise Denied('Conflicting or expired identity')
            return state
        if event.identity.expires <= watermark:
            raise Denied('Expired identity')
        return put(replace(run, identity=event.identity))
    if event.kind == 'bind':
        if not isinstance(event.binding, Binding) or run.identity is None or run.expired:
            raise Denied('No usable preflight')
        if run.binding is not None and run.binding != event.binding:
            raise Denied('Conflicting binding')
        return put(replace(run, binding=event.binding))
    if event.kind == 'park':
        if not event.reader_settled:
            raise Denied('Reader has not settled')
        return replace(state, active=None, epoch=state.epoch + 1)
    if event.kind == 'resolve':
        return replace(put(replace(run, tombstone=True)), active=None, epoch=state.epoch + 1)
    raise Denied('Unknown event')
