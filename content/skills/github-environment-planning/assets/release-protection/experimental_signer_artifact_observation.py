"""Combine synthetic Signer source and output observations under matching pins.

This unwired fixture returns a digest, never a release or recovery decision. It
cannot authenticate the supplied pins or endpoints, prove that Signer wrote an
S3 version, verify an AWS signature, establish independent signer custody, or
prove freshness or atomicity. A change between reads or after the final read
can evade observation; all credentials, clocks, administrators, and the remote
state still need independent protection.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json

import experimental_signer_source_observation as source_observation
import experimental_signer_output_observation as output_observation


class ArtifactObservationError(RuntimeError):
    """The synthetic artifact observations are inconsistent or unavailable."""


@dataclass(frozen=True)
class ArtifactPins:
    source: source_observation.SourcePins
    output: output_observation.OutputPins


def observe_artifact(sts, iam, client, signer, s3, pins, *, clock=lambda: datetime.now(timezone.utc)):
    """Return a fixture-only digest after matching job pins and observations."""
    try:
        if (type(pins) is not ArtifactPins
                or type(pins.source) is not source_observation.SourcePins
                or type(pins.output) is not output_observation.OutputPins):
            raise ValueError('Invalid synthetic artifact pins')
        # Reject a cross-job/profile/reader mixture before contacting AWS.
        source_observation._validate(pins.source)
        output_observation._validate(pins.output)
        if pins.source.signer != pins.output.signer or not callable(clock):
            raise ValueError('Source and output job pins differ')

        def read():
            return {
                'source': source_observation.observe_source(sts, signer, s3, pins.source, clock=clock),
                'output': output_observation.observe_output(sts, iam, client, signer, s3, pins.output, clock=clock),
            }

        first, second = read(), read()
        if first != second:
            raise ValueError('Fixture artifact observations changed')
        raw = json.dumps(first, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii')
        return hashlib.sha256(b'issue-868/signer-artifact-observation/v1\0' + raw).hexdigest()
    except Exception:
        raise ArtifactObservationError('Fixture artifact observation unavailable or changed') from None
