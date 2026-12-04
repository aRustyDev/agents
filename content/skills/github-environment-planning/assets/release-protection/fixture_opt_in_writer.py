"""Apply one opt-in change in an already reserved disposable fixture."""

from dataclasses import dataclass
import re

from experimental_checkpoint import Target
from fixture_effect_broker import App, EffectError, FixtureEffectBroker


@dataclass(frozen=True)
class OptInObservation:
    previous: str
    current: str


class FixtureOptInWriter:
    def __init__(self, broker, app):
        if type(broker) is not FixtureEffectBroker or type(app) is not App or app.role != 'writer':
            raise EffectError('Invalid fixture writer')
        self._broker, self._app = broker, app

    def set_enabled(self, reservation, enabled, app_jwt, *, mint_id, write_id, revoke_id):
        """Return observations after readback and revocation, with the reservation held."""
        ids = (mint_id, write_id, revoke_id)
        if (type(enabled) is not bool or any(type(i) is not str or not re.fullmatch(r'[0-9a-f]{32}', i) for i in ids)
                or len(set(ids)) != len(ids)):
            raise EffectError('Invalid fixture writer request')
        desired = 'true' if enabled else 'false'
        lease = self._broker.mint(reservation, mint_id, self._app, app_jwt)
        try:
            previous = self._broker.read_opt_in(lease)
            repo = self._broker._repo
            target = Target('repository_variable', repo.repository_id, repo.variable,
                            f'set_{desired}', before=previous)
            self._broker.write(lease, write_id, target)
            current = self._broker.read_opt_in(lease)
            if current != desired:
                raise EffectError('Fixture opt-in readback differs from requested value')
        finally:
            self._broker.revoke(lease, revoke_id)
        return OptInObservation(previous, current)
