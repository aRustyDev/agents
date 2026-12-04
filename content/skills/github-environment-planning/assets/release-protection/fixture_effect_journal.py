"""Private effects for a trusted fixture caller using a reviewed target.

The adapter must handle all reads of the widened journal. The reservation-only
HTTP handler cannot read an effect-enabled history.
"""

from dataclasses import asdict
import re

import experimental_repository_reservation as reservations
import fixture_effect_broker as broker


_EVENTS = {'effect_prepared', 'effect_started', 'effect_observed', 'effect_unsent'}


def _decode(payload):
    try:
        value = dict(payload)
        value['reservation'] = broker.Reservation(**value['reservation'])
        value['app'] = broker.App(**value['app'])
        if value['target'] is not None:
            value['target'] = broker.checkpoint.Target(**value['target'])
        effect = broker.Effect(**value)
        if asdict(effect) != payload:
            raise ValueError('effect shape')
        return effect
    except (KeyError, TypeError, ValueError):
        raise broker.EffectError('Invalid effect journal entry') from None


class EffectJournal(reservations.ReservationService):
    """Keep fixture scope and exact request bindings through restart."""

    def __init__(self, journal, *, repository, apps, **config):
        super().__init__(journal, **config)
        self._repo = broker.binding._repository(repository)
        self._apps = frozenset(apps)
        if self.origin != broker._GITHUB or self.repository_id != self._repo.repository_id:
            raise broker.EffectError('Fixture repository differs from reservation')

    def _check(self, effect, reservation):
        if (type(effect) is not broker.Effect or type(effect.reservation) is not broker.Reservation
                or effect.reservation.origin != self.origin
                or type(effect.reservation.repository_id) is not int
                or effect.reservation.repository_id != self.repository_id
                or reservation is None or effect.reservation.operation_id != reservation['request_id']
                or type(effect.reservation.generation) is not int
                or effect.reservation.generation != reservation['expected_revision']
                or type(effect.effect_id) is not str or not re.fullmatch(r'[0-9a-f]{32}', effect.effect_id)
                or type(effect.app) is not broker.App or effect.app not in self._apps
                or not broker._positive(effect.app.app_id) or not broker._positive(effect.app.installation_id)
                or effect.app.role not in broker._GRANTS):
            raise broker.EffectError('Effect is outside the active reservation')
        if effect.kind == 'token_mint':
            if effect.mint_effect_id is not None or effect.target is not None:
                raise broker.EffectError('Invalid mint binding')
            request = broker._mint_request(self.repository_id, effect.app)
        else:
            if type(effect.mint_effect_id) is not str or not re.fullmatch(r'[0-9a-f]{32}', effect.mint_effect_id):
                raise broker.EffectError('Missing mint binding')
            if effect.kind == 'token_revoke' and effect.target is None:
                request = broker._REVOKE
            else:
                kind, request = broker._write_request(self._repo, effect.app, effect.target)
                if kind != effect.kind:
                    raise broker.EffectError('Effect kind differs from bound request')
        digest = broker._request_digest(effect.reservation, effect.kind, effect.app, request,
                                        effect.mint_effect_id, effect.target)
        if effect.request_digest != digest:
            raise broker.EffectError('Effect digest differs from bound request')
        return request.status

    def _transition(self, state, unresolved, reservation, event, effect, status):
        expected_status = self._check(effect, reservation)
        if event not in _EVENTS or (event == 'effect_observed' and type(status) is not int):
            raise broker.EffectError('Invalid effect transition')
        if status != (expected_status if event == 'effect_observed' else None):
            raise broker.EffectError('Invalid effect status')
        key = effect.effect_id
        if event == 'effect_prepared':
            if unresolved is not None or key in state:
                raise broker.EffectError('Effect slot is held or request already exists')
            writes = {'callback_reject', 'variable_patch'}
            for _, recorded in state.values():
                if effect.kind in writes and recorded.kind in writes:
                    raise broker.EffectError('Reservation already has a fixture write')
                if effect.kind == recorded.kind == 'token_mint' and effect.app == recorded.app:
                    raise broker.EffectError('App already has a mint in this reservation')
            if effect.mint_effect_id is not None:
                mint = state.get(effect.mint_effect_id)
                if mint is None or mint[0] != 'effect_observed' or mint[1].kind != 'token_mint' or mint[1].app != effect.app:
                    raise broker.EffectError('Token mint was not observed')
                if any(other.kind == 'token_revoke' and other.mint_effect_id == effect.mint_effect_id
                       for _, other in state.values()):
                    raise broker.EffectError('Token lease was revoked or is being revoked')
        else:
            previous = 'effect_started' if event == 'effect_observed' else 'effect_prepared'
            if unresolved != key or state.get(key) != (previous, effect):
                raise broker.EffectError('Effect transition does not match the held request')
        state[key] = (event, effect)
        return None if event == 'effect_observed' else key

    def _effect_state(self):
        revision, events = self._read_events()
        reservation = self._replay_reservation(events[:1])
        state, unresolved = {}, None
        for event in events[1:]:
            payload = event['payload']
            if type(payload) is not dict or set(payload) != {'effect', 'status'}:
                raise broker.EffectError('Invalid effect journal entry')
            unresolved = self._transition(state, unresolved, reservation, event['kind'],
                                          _decode(payload['effect']), payload['status'])
        return revision, events, reservation, state, unresolved

    def _state(self):
        return self._effect_state()[:3]

    def _record(self, event, effect, status=None):
        revision, events, reservation, state, unresolved = self._effect_state()
        self._transition(state, unresolved, reservation, event, effect, status)
        self._append_event(revision, events, event, {'effect': asdict(effect), 'status': status})
        return True

    def prepare(self, effect):
        return self._record('effect_prepared', effect)

    def start(self, effect):
        return self._record('effect_started', effect)

    def observe(self, effect, status):
        return self._record('effect_observed', effect, status)

    def verify_lease(self, lease):
        if type(lease) is not broker.Lease:
            return False
        _, _, _, state, unresolved = self._effect_state()
        mint = state.get(lease.mint_effect_id)
        return (unresolved is None and mint is not None and mint[0] == 'effect_observed'
                and mint[1].kind == 'token_mint' and mint[1].reservation == lease.reservation
                and mint[1].app == lease.app
                and all(effect.kind != 'token_revoke' or effect.mint_effect_id != lease.mint_effect_id
                        for _, effect in state.values()))

    def recover_unsent(self, effect):
        """Record non-start only, leaving the reservation held."""
        return self._record('effect_unsent', effect)
