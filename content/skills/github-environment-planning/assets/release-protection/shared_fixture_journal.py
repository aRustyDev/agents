"""Private fixture composition: one journal, one permanently held effect slot.

Authentication of webhook/OIDC observations is a trusted caller obligation.
No HTTP handler, settlement, live wiring, or unlock is provided here.
"""
from dataclasses import asdict, replace

import experimental_repository_reservation as reservations
import fixture_effect_broker as broker
import fixture_effect_journal as effects
import inbox_transitions as inbox


class SharedFixtureJournal(effects.EffectJournal):
    """Replay inbox and effect transitions from the same CAS append history."""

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
        for entry in events:
            kind, payload = entry['kind'], entry['payload']
            if kind == 'shared_reserve':
                if (reservation is not None or type(payload) is not dict
                        or set(payload) != {'slot', 'reservation', 'inbox'}
                        or payload['slot'] not in ('writer', 'release')):
                    raise reservations.ReservationError('Invalid shared reservation')
                candidate = payload['reservation']
                reservation = self._replay_reservation(({'kind': 'reservation', 'payload': candidate,
                                                          'sequence': entry['sequence']},))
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
                event = inbox.decode_event(kind[6:], payload)
                if event.kind not in ('observe', 'webhook', 'preflight', 'bind'):
                    raise reservations.ReservationError('Inbox transition disabled')
                if event.kind in ('preflight', 'bind') and slot != 'release':
                    raise reservations.ReservationError('Release reservation required')
                projection = inbox.apply(projection, event)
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
        self._append_event(revision, events, 'shared_reserve', {'slot': slot, 'reservation': value, 'inbox': encoded})
        return broker.Reservation(self.origin, self.repository_id, request.request_id, revision)

    def reserve_release(self, principal, request, event):
        return self._reserve_shared(principal, request, 'release', event)

    def reserve_writer(self, principal, request):
        return self._reserve_shared(principal, request, 'writer')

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
        self._append_event(revision, events, 'inbox_' + kind, payload)
        return revision + 1

    def _record(self, event, effect, status=None):
        revision, events, reservation, slot, projection, state, unresolved = self._shared_state()
        self._check_slot(event, effect, reservation, slot, projection)
        self._transition(state, unresolved, reservation, event, effect, status)
        self._append_event(revision, events, event, {'effect': asdict(effect), 'status': status})
        return True
