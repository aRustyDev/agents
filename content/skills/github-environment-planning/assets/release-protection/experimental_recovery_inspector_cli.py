"""Read-only inspection of projected journal history and signed fixture evidence.

This command does not authorize recovery or settlement. Its pins and observed
snapshot digest must be independently supplied; it cannot establish freshness,
provenance, key custody, account ownership of the API, or writer exclusion.
"""
import argparse
import json
import sys

import experimental_aws_client as aws
import experimental_blob_authority as blob
import experimental_recovery_inspection as inspection
import recovery_attestation as attestation


_UNKNOWN = ('live_freshness', 'snapshot_provenance', 'outcome_truth',
            'writer_exclusion', 'request_settlement', 'authority_integrity',
            'api_account_binding', 'signer_key_custody')


def inspect(client, parser, intent, snapshot_digest, outcome, evidence, report, *,
            authority_incarnation, witness_revision, witness_head):
    """Return sanitized claims; an accepted inspection is not authority to act."""
    claims = {name: 'unknown' for name in _UNKNOWN}
    claims.update({'history_and_signed_bindings': 'unknown', 'settlement_authority': 'not_granted'})
    try:
        entries = client.history()
        inspection.inspect(parser, intent, snapshot_digest, outcome, evidence, report,
                           authority_incarnation=authority_incarnation,
                           witness_revision=witness_revision, witness_head=witness_head,
                           entries=entries)
        claims['history_and_signed_bindings'] = 'pass'
        return {'result': 'pass', 'claims': claims}
    except Exception:
        claims['history_and_signed_bindings'] = 'fail'
        return {'result': 'fail', 'claims': claims}


def _read(path, limit):
    with open(path, 'rb') as source:
        data = source.read(limit + 1)
    if not 0 < len(data) <= limit:
        raise ValueError('invalid input')
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('config', 'intent', 'evidence', 'report'):
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args(argv)
    try:
        config = json.loads(_read(args.config, 65536), object_pairs_hook=attestation._unique,
                            parse_constant=lambda _: (_ for _ in ()).throw(ValueError('invalid constant')))
        required = {'region', 'account_id', 'api_id', 'stage', 'domain', 'repository_id',
                    'authority_incarnation', 'witness_revision', 'witness_head', 'snapshot_digest',
                    'outcome', 'key_epoch', 'public_jwk', 'forbidden_public_keys'}
        if type(config) is not dict or set(config) != required or type(config['forbidden_public_keys']) is not list:
            raise ValueError('invalid configuration')
        intent = blob._decode(_read(args.intent, 2048))
        trust = attestation.RecoveryTrust(config['domain'], config['repository_id'], config['key_epoch'])
        verifier = attestation.RecoveryAttestationParser(
            trust, config['public_jwk'], forbidden_public_keys=tuple(config['forbidden_public_keys']))
        import botocore.session
        credentials = botocore.session.get_session().get_credentials()
        signer = aws.SigV4Signer(credentials, config['region'])
        client = aws.JournalApiClient(region=config['region'], account_id=config['account_id'],
            api_id=config['api_id'], stage=config['stage'], domain=config['domain'],
            repository_id=config['repository_id'], signer=signer, transport=aws.HTTPSOnce())
        result = inspect(client, verifier, intent, config['snapshot_digest'], config['outcome'],
                         _read(args.evidence, attestation.MAX_EVIDENCE), _read(args.report, 8192),
                         authority_incarnation=config['authority_incarnation'],
                         witness_revision=config['witness_revision'], witness_head=config['witness_head'])
    except Exception:
        result = {'result': 'fail', 'claims': {**{name: 'unknown' for name in _UNKNOWN},
                  'history_and_signed_bindings': 'fail', 'settlement_authority': 'not_granted'}}
    print(json.dumps(result, sort_keys=True, separators=(',', ':')))
    return 0 if result['result'] == 'pass' else 1


if __name__ == '__main__':
    sys.exit(main())
