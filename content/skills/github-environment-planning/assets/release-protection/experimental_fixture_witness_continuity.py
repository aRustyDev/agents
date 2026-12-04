"""Check fixture witness history against a separately protected floor.

This is not an authority, a freshness proof, or a recovery verifier. A caller
must obtain the floor from separately protected, current storage, authenticate
the witness and journal sources, pin their physical identities, and exclude
unauthorized writers. A restored floor can make a restored witness pass. This
check verifies hash framing and ancestry, not legal transitions, the truth of
recovery claims, quiescence, or settlement of external requests.
"""
import hashlib

import experimental_fixture_witness as witness
import experimental_history_authority as history


def check_extension(floor_row, current_row, pins, appended):
    """Check that current fixture bytes extend an externally supplied floor.

    ``appended`` contains only entries after the floor, in sequence. A matching
    witness is a binding check, not authorization to advance or recover.
    """
    try:
        floor_revision, floor_head = witness.decode_witness(floor_row, pins)
        current_revision, current_head = witness.decode_witness(current_row, pins)
        if (type(appended) is not tuple or current_revision < floor_revision
                or len(appended) != current_revision - floor_revision):
            raise ValueError('invalid witness extension')
        previous = floor_head
        for sequence, entry in enumerate(appended, start=floor_revision):
            if type(entry) is not bytes or not 0 < len(entry) <= 2048:
                raise ValueError('invalid extension entry')
            record, _ = history._decode(entry, sequence, previous)
            if record.domain != pins.domain:
                raise ValueError('extension domain mismatch')
            previous = hashlib.sha256(entry).hexdigest()
        if previous != current_head:
            raise ValueError('witness head mismatch')
        return current_revision, current_head
    except Exception:
        raise witness.FixtureWitnessError('Fixture witness continuity unavailable or mismatched') from None
