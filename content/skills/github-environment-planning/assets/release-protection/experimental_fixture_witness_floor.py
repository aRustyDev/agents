"""In-memory model of a conditional witness floor, for fixtures only.

This model is not a service, an independent authority, or a recovery verifier.
Its lock represents a single trusted, shared atomic boundary; it provides no
durability, caller authentication, administrator isolation, proof of history
truth, or assurance that external requests have settled. Replacing this object
with a copy made from an old row loses the floor. Never use it to authorize a
release or recovery.
"""
from copy import deepcopy
from threading import Lock

import experimental_fixture_witness as witness
import experimental_fixture_witness_continuity as continuity


class FixtureWitnessFloor:
    """Model one atomic comparison and hash-linked advance of a fixture floor."""

    def __init__(self, pins, initial_row):
        witness.decode_witness(initial_row, pins)
        self._pins = pins
        self._row = deepcopy(initial_row)
        self._lock = Lock()

    def read(self):
        """Return an isolated copy of the current modeled floor."""
        with self._lock:
            return deepcopy(self._row)

    def compare_and_advance(self, expected, replacement, appended):
        """Advance exactly once if the protected floor still equals expected.

        A stale expected value returns False; an invalid matching extension
        raises FixtureWitnessError. Success only models a floor update. It does
        not prove that the source history is authorized or safe for recovery.
        """
        with self._lock:
            expected_copy = deepcopy(expected)
            replacement_copy = deepcopy(replacement)
            expected_revision, _ = witness.decode_witness(expected_copy, self._pins)
            if expected_copy != self._row:
                return False
            revision, _ = continuity.check_extension(expected_copy, replacement_copy, self._pins, appended)
            if revision <= expected_revision:
                raise witness.FixtureWitnessError('Fixture witness must advance')
            self._row = replacement_copy
            return True
