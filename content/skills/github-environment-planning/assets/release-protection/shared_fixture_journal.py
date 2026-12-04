"""Private fixture composition with separately verified known-outcome settlement.

Authentication of webhook/OIDC observations is a trusted caller obligation.
No HTTP handler or live wiring is provided here.
"""
from dataclasses import asdict, replace
import hashlib
import re

import experimental_repository_reservation as reservations
import fixture_effect_broker as broker
import fixture_effect_journal as effects
import inbox_transitions as inbox


class SharedFixtureJournal(effects.EffectJournal):
    """Replay inbox and effect transitions from the same CAS append history."""

    def __init__(self, journal, *, recovery_roles=frozenset(), settlement_verifier=None, **config):
        super().__init__(journal, **config)
        if (type(recovery_roles) is not frozenset or not recovery_roles <= self._readers
                or recovery_roles & self._reservers
                or (settlement_verifier is not None and not callable(settlement_verifier))):
            raise reservations.ReservationError('Invalid recovery configuration')
        self._recovery_roles = recovery_roles
        self._settlement_verifier = settlement_verifier
        if any(type(app) is not broker.App or not broker._positive(app.app_id)
               or not broker._positive(app.installation_id) or app.role not in broker._GRANTS for app in self._apps):
            raise reservations.ReservationError('Invalid fixture Apps')
        apps = sorted((asdict(app) for app in self._apps), key=lambda app: (app['role'], app['app_id'], app['installation_id']))
        raw = reservations._json({'version': 1, 'origin': self.origin, 'repository': asdict(self._repo), 'apps': apps}).encode('ascii')
        self._fixture_digest = hashlib.sha256(b'issue-868/fixture-configuration/v1\0' + raw).hexdigest()


    def _settlement_transition(self, payload, sequence, previous, reservation, slot, projection, state, unresolved):
        if (type(payload) is not dict or set(payload) != {'kind', 'operation_id', 'generation', 'revision',
                'head', 'recovery_role', 'report_digest', 'inbox'} or reservation is None
                or payload['revision'] != sequence or type(payload['revision']) is not int
                or payload['head'] != previous or payload['operation_id'] != reservation['request_id']
                or type(payload['generation']) is not int or payload['generation'] != reservation['expected_revision']
                or payload['recovery_role'] not in self._recovery_roles
                or type(payload['report_digest']) is not str
                or not re.fullmatch(r'[0-9a-f]{64}', payload['report_digest']) or unresolved is not None):
            raise reservations.ReservationError('Invalid settlement binding')
        completed = [effect for status, effect in state.values() if status == 'effect_observed']
        if any(status != 'effect_observed' for status, _ in state.values()):
            raise reservations.ReservationError('Unsettled effect')
        mints = [effect for effect in completed if effect.kind == 'token_mint']
        if any(not any(x.kind == 'token_revoke' and x.mint_effect_id == mint.effect_id
                       and x.app == mint.app for x in completed) for mint in mints):
            raise reservations.ReservationError('Unrevoked mint')
        if type(payload['inbox']) is not dict or set(payload['inbox']) != {'kind', 'payload'}:
            raise reservations.ReservationError('Invalid settlement event')
        event = inbox.decode_event(**payload['inbox'])
        kind = payload['kind']
        run = next((r for r in projection.runs if r.key == projection.active), None)
        if kind == 'park':
            if (slot != 'release' or event.kind != 'park' or run is None or run.identity is None
                    or run.expired or max(projection.watermark, event.now) >= run.identity.expires
                    or run.identity_authorization_epoch != projection.authorization_epoch
                    or not any(m.app.role == 'graph_reader' for m in mints)
                    or any(x.kind in ('callback_reject', 'variable_patch') for x in completed)):
                raise reservations.ReservationError('Preflight not settled')
        elif kind == 'resolve':
            callbacks = [x for x in completed if x.kind == 'callback_reject']
            if slot != 'release' or event.kind != 'resolve' or run is None or len(callbacks) != 1:
                raise reservations.ReservationError('Callback not settled')
            target = callbacks[0].target
            if (run.binding is None or target is None or
                    (target.run_id, target.attempt, target.deployment_id, target.protected_job_id) !=
                    (run.key.run_id, run.key.attempt, run.binding.deployment_id, run.binding.job_id)):
                raise reservations.ReservationError('Callback binding differs')
        elif kind == 'writer':
            if (slot != 'writer' or event.kind != 'writer_update'
                    or len([x for x in completed if x.kind == 'variable_patch']) != 1):
                raise reservations.ReservationError('Writer not settled')
        else:
            raise reservations.ReservationError('Unknown settlement')
        return inbox.apply(projection, event)

    def _check_slot(self, event, effect, reservation, slot, projection):
        if slot == 'writer':
            if effect.app.role not in ('writer', 'metadata_reader') or effect.kind == 'callback_reject':
                raise broker.EffectError('Effect outside writer reservation')
        elif slot == 'release':
            if effect.app.role == 'writer' or effect.kind == 'variable_patch':
                raise broker.EffectError('Effect outside release reservation')
            if effect.kind == 'callback_reject' and event in ('effect_prepared', 'effect_started'):
                run = next((r for r in projection.runs if r.key == projection.active), None)
                target = effect.target
                if (run is None or run.tombstone or run.expired or run.identity is None
                        or run.identity_authorization_epoch != projection.authorization_epoch
                        or run.binding is None or not run.webhooks or target is None
                        or (target.run_id, target.attempt, target.deployment_id, target.protected_job_id)
                        != (run.key.run_id, run.key.attempt, run.binding.deployment_id, run.binding.job_id)
                        or any(w.deployment_id != run.binding.deployment_id for w in run.webhooks)):
                    raise broker.EffectError('Callback differs from durable binding')
        else:
            raise broker.EffectError('No shared reservation')
        return self._check(effect, reservation)

    def _shared_state(self):
        revision, events = self._read_events()
        projection, reservation, slot = inbox.State(), None, None
        state, unresolved = {}, None
        used_request_ids = set()
        for entry in events:
            kind, payload = entry['kind'], entry['payload']
            if kind == 'shared_reserve':
                if (reservation is not None or type(payload) is not dict
                        or set(payload) != {'slot', 'reservation', 'inbox', 'fixture_digest'}
                        or payload['fixture_digest'] != self._fixture_digest
                        or payload['slot'] not in ('writer', 'release')):
                    raise reservations.ReservationError('Invalid shared reservation')
                candidate = payload['reservation']
                reservation = self._replay_reservation(({'kind': 'reservation', 'payload': candidate,
                                                          'sequence': entry['sequence']},))
                if reservation['request_id'] in used_request_ids:
                    raise reservations.ReservationError('Reservation request reused')
                used_request_ids.add(reservation['request_id'])
                slot = payload['slot']
                if slot == 'release':
                    if type(payload['inbox']) is not dict or set(payload['inbox']) != {'kind', 'payload'}:
                        raise reservations.ReservationError('Invalid inbox reservation')
                    event = inbox.decode_event(**payload['inbox'])
                    if event.kind != 'reserve':
                        raise reservations.ReservationError('Invalid inbox reservation')
                    projection = replace(inbox.apply(projection, event), epoch=entry['sequence'])
                elif payload['inbox'] is not None or projection.active is not None:
                    raise reservations.ReservationError('Inbox slot occupied')
            elif kind.startswith('inbox_'):
                if kind == 'inbox_webhook':
                    if (type(payload) is not dict or set(payload) != {'fixture_digest', 'event'}
                            or payload['fixture_digest'] != self._fixture_digest):
                        raise reservations.ReservationError('Fixture configuration mismatch')
                    payload = payload['event']
                event = inbox.decode_event(kind[6:], payload)
                if event.kind not in ('observe', 'webhook', 'preflight', 'bind'):
                    raise reservations.ReservationError('Inbox transition disabled')
                if event.kind in ('preflight', 'bind') and slot != 'release':
                    raise reservations.ReservationError('Release reservation required')
                projection = inbox.apply(projection, event)
            elif kind == 'shared_settle':
                projection = self._settlement_transition(payload, entry['sequence'], entry['previous'],
                                                         reservation, slot, projection, state, unresolved)
                reservation, slot, state, unresolved = None, None, {}, None
            elif kind in effects._EVENTS:
                if type(payload) is not dict or set(payload) != {'effect', 'status'}:
                    raise broker.EffectError('Invalid effect entry')
                effect = effects._decode(payload['effect'])
                self._check_slot(kind, effect, reservation, slot, projection)
                unresolved = self._transition(state, unresolved, reservation, kind, effect, payload['status'])
            else:
                raise reservations.ReservationError('Unknown shared event')
        return revision, events, reservation, slot, projection, state, unresolved

    def _state(self):
        revision, events, reservation, _, _, _, _ = self._shared_state()
        return revision, events, reservation

    def _effect_state(self):
        revision, events, reservation, _, _, state, unresolved = self._shared_state()
        return revision, events, reservation, state, unresolved

    def reserve(self, principal, request):
        raise reservations.ReservationError('Use a typed shared reservation')

    def _reserve_shared(self, principal, request, slot, event=None):
        self._authorize(principal, self._reservers)
        if (type(request) is not reservations.ReserveRequest or not reservations._request_id(request.request_id)
                or type(request.expected_revision) is not int or request.expected_revision < 1):
            raise reservations.ReservationError('Invalid request')
        revision, events, reservation, _, projection, _, _ = self._shared_state()
        if reservation is not None or revision != request.expected_revision:
            raise reservations.ReservationError('Shared slot occupied or revision changed')
        if any(entry['kind'] == 'shared_reserve' and entry['payload']['reservation']['request_id'] == request.request_id
               for entry in events):
            raise reservations.ReservationError('Reservation request reused')
        encoded = None
        if slot == 'release':
            kind, payload = inbox.encode_event(event)
            if kind != 'reserve':
                raise reservations.ReservationError('Invalid release reservation')
            inbox.apply(projection, event)
            encoded = {'kind': kind, 'payload': payload}
        elif slot != 'writer' or projection.active is not None:
            raise reservations.ReservationError('Invalid writer reservation')
        value = {'request_id': request.request_id, 'role_id': principal.role_id,
                 'expected_revision': revision}
        self._append_event(revision, events, 'shared_reserve', {'slot': slot, 'reservation': value, 'inbox': encoded,
                                                                'fixture_digest': self._fixture_digest})
        return broker.Reservation(self.origin, self.repository_id, request.request_id, revision)

    def reserve_release(self, principal, request, event):
        return self._reserve_shared(principal, request, 'release', event)

    def reserve_writer(self, principal, request):
        return self._reserve_shared(principal, request, 'writer')

    def settle(self, principal, *, expected_revision, expected_head, operation_id, generation, kind, event):
        """Settle known effects only after an independent configured verifier approves.

        The verifier receives immutable serialized evidence and must return a
        nonempty bytes report only after independently verifying the outcome and
        drainage and retaining the report independently. Inspect the journal
        if a verified settlement append returns an uncertain outcome.
        """
        self._authorize(principal, self._recovery_roles)
        if self._settlement_verifier is None:
            raise reservations.ReservationError('Settlement disabled')
        revision, events, reservation, slot, projection, state, unresolved = self._shared_state()
        head = hashlib.sha256(self._genesis if not events else reservations._json(events[-1]).encode('ascii')).hexdigest()
        if type(expected_revision) is not int or revision != expected_revision or expected_head != head:
            raise reservations.ReservationError('Stale settlement')
        event_kind, event_payload = inbox.encode_event(event)
        # A matching recovery request that observes expiry must durably advance
        # the clock before denial, without granting recovery roles general
        # permission to append arbitrary inbox events.
        run = next((r for r in projection.runs if r.key == projection.active), None)
        if (kind == 'park' and event_kind == 'park' and slot == 'release' and reservation is not None
                and reservation['request_id'] == operation_id and type(generation) is int
                and reservation['expected_revision'] == generation and event.key == projection.active
                and event.expected_epoch == projection.epoch and run is not None and run.identity is not None
                and max(projection.watermark, event.now) >= run.identity.expires):
            observation = inbox.Event('observe', event.key, event.now)
            observed = inbox.apply(projection, observation)
            if observed != projection:
                _, payload = inbox.encode_event(observation)
                self._append_event(revision, events, 'inbox_observe', payload)
            raise reservations.ReservationError('Preflight expired')
        payload = {'kind': kind, 'operation_id': operation_id, 'generation': generation,
                   'revision': revision, 'head': head, 'recovery_role': principal.role_id,
                   'report_digest': '0' * 64, 'inbox': {'kind': event_kind, 'payload': event_payload}}
        self._settlement_transition(payload, revision, head, reservation, slot, projection, state, unresolved)
        evidence = reservations._json({'settlement': payload, 'slot': slot,
            'effects': [{'status': status, 'effect': asdict(effect)} for status, effect in state.values()],
            'inbox': asdict(projection)}).encode('ascii')
        report = self._settlement_verifier(evidence)
        if type(report) is not bytes or not report:
            raise reservations.ReservationError('Verifier did not establish settlement')
        payload['report_digest'] = hashlib.sha256(report).hexdigest()
        self._append_event(revision, events, 'shared_settle', payload)
        return True

    def append_inbox(self, principal, event, expected_revision):
        self._authorize(principal, self._reservers)
        if event.kind not in ('observe', 'webhook', 'preflight', 'bind'):
            raise reservations.ReservationError('Inbox transition disabled')
        revision, events, _, slot, projection, _, _ = self._shared_state()
        if type(expected_revision) is not int or revision != expected_revision:
            raise reservations.ReservationError('Revision changed')
        if event.kind in ('preflight', 'bind') and slot != 'release':
            raise reservations.ReservationError('Release reservation required')
        kind, payload = inbox.encode_event(event)
        updated = inbox.apply(projection, event)
        if updated == projection:
            return revision
        if kind == 'webhook':
            payload = {'fixture_digest': self._fixture_digest, 'event': payload}
        self._append_event(revision, events, 'inbox_' + kind, payload)
        return revision + 1

    def _record(self, event, effect, status=None):
        revision, events, reservation, slot, projection, state, unresolved = self._shared_state()
        self._check_slot(event, effect, reservation, slot, projection)
        self._transition(state, unresolved, reservation, event, effect, status)
        self._append_event(revision, events, event, {'effect': asdict(effect), 'status': status})
        return True
