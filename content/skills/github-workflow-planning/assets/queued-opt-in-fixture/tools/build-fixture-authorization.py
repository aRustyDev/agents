#!/usr/bin/env python3
"""Build inert fixture-only review files from explicitly reviewed assertions.

This does NOT authenticate verifier output or establish release authorization.
The shipped stage bridge must independently verify the artifact at runtime.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]


def fail(message):
    raise ValueError(message)


def load(path, limit=65536):
    def unique(pairs):
        d = {}
        for key, value in pairs:
            if key in d:
                fail('duplicate JSON key')
            d[key] = value
        return d
    data = path.read_bytes()
    if len(data) > limit:
        fail('input too large')
    obj = json.loads(data, object_pairs_hook=unique)
    if not isinstance(obj, dict):
        fail('expected JSON object')
    return obj


def digest(data):
    return hashlib.sha256(data).hexdigest()


def build(review, result, output, fixture_repository, fixture_repository_id):
    # A reviewer supplies the exact expected verifier record and policy; this
    # explicit comparison is not evidence of independent review by itself.
    if set(review) != {'fixture_only', 'request_id', 'policy', 'expected_record', 'expected_attestation_identity', 'synthetic_fields'} or review['fixture_only'] is not True:
        fail('fixture-only reviewed inputs required')
    request = review['request_id']
    if not isinstance(request, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', request):
        fail('invalid fixture request id')
    policy = review['policy']
    record = load(result / 'artifact-record.json')
    identity = load(result / 'attestation-identity.json', 1024)
    if record != review['expected_record']:
        fail('verifier record differs from reviewed expected record')
    if set(identity) != {'scheme', 'digest'} or identity.get('scheme') != 'dsse-cert-sha256-v1' or not isinstance(identity.get('digest'), str) or not re.fullmatch(r'sha256:[0-9a-f]{64}', identity['digest']):
        fail('unexpected attestation identity')
    if identity != review['expected_attestation_identity']:
        fail('attestation identity differs from reviewed expected identity')
    if (result / 'bundle').stat().st_size > 20 * 1024 * 1024:
        fail('fixture bundle too large')
    bundle = (result / 'bundle').read_bytes()
    if digest(bundle) != record.get('bundle_sha256'):
        fail('bundle does not match verifier record')
    policy_keys = {'version', 'repository', 'repository_id', 'producer_workflow', 'producer_workflow_id', 'signer_workflow', 'signer_digest', 'predicate_type', 'bundle_path', 'producer_ref'}
    if not isinstance(policy, dict) or set(policy) != policy_keys or type(policy['version']) is not int or policy['version'] != 1:
        fail('reviewed dispatch artifact policy required')
    if policy['repository'] != record.get('repository') or policy['repository_id'] != record.get('repository_id') or policy['producer_workflow_id'] != record.get('producer_workflow_id'):
        fail('reviewed policy and verifier record disagree')
    if not isinstance(policy['repository'], str) or not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', policy['repository']):
        fail('invalid fixture repository')
    if not isinstance(fixture_repository, str) or not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', fixture_repository) or not isinstance(fixture_repository_id, str) or not re.fullmatch(r'[1-9][0-9]*', fixture_repository_id):
        fail('valid independently verified fixture repository and numeric ID required')
    if fixture_repository.lower() == 'arustydev/issue-868-protection-fixture' or fixture_repository_id == '1476240218':
        fail('shared actor fixture is forbidden')
    if policy['repository'] != fixture_repository or policy['repository_id'] != fixture_repository_id:
        fail('policy and verifier record do not match selected fixture repository and ID')
    if policy['producer_workflow'] != '.github/workflows/fixture-producer.yml':
        fail('unexpected fixture workflow')
    if policy['signer_workflow'] != policy['repository'] + '/' + policy['producer_workflow']:
        fail('fixture signer workflow must match producer')
    if not isinstance(policy['signer_digest'], str) or not re.fullmatch(r'[0-9a-f]{40}', policy['signer_digest']) or policy['signer_digest'] != record.get('source_sha'):
        fail('dispatch signer revision differs from reviewed source')
    if policy['bundle_path'] != 'lambda.zip' or policy['predicate_type'] != 'https://example.invalid/issue-868/optin-queue-fixture/v1' or policy['producer_ref'] != 'refs/heads/main':
        fail('unexpected fixture producer policy')
    f = review['synthetic_fields']
    expected_fields = {'pull_request', 'producer_check_run_id', 'head_ref', 'release_version', 'release_packages'}
    if not isinstance(f, dict) or set(f) != expected_fields:
        fail('synthetic fields must be explicitly supplied')
    assets = [{'name': 'lambda.zip', 'size': len(bundle), 'sha256': digest(bundle)}]
    canonical = json.dumps(assets, ensure_ascii=True, sort_keys=True, separators=(',', ':')).encode('utf-8')
    archive = record.get('archive_sha256')
    if not isinstance(archive, str) or not re.fullmatch(r'sha256:[0-9a-f]{64}', archive):
        fail('invalid archive digest')
    auth = {'authorized': True, 'identity_schema': 'repo-init-stage/v1', 'repository_id': record['repository_id'],
            'base_repository_id': record['repository_id'], 'head_repository_id': record['repository_id'],
            'base_ref': 'refs/heads/main', 'head_ref': f['head_ref'], 'pull_request': f['pull_request'],
            'mode': 'candidate', 'source_sha': record['source_sha'], 'final_head_sha': record['source_sha'],
            'artifact_id': record['artifact_id'], 'archive_sha256': archive[7:],
            'producer_workflow': policy['producer_workflow'], 'producer_run_id': record['producer_run_id'],
            'producer_attempt': record['producer_attempt'], 'producer_workflow_id': record['producer_workflow_id'],
            'producer_check_run_id': f['producer_check_run_id'], 'release_version': f['release_version'],
            'target': 'synthetic-local-markers-only', 'attestation_digest': identity['digest'],
            'bundle_path': policy['bundle_path'], 'bundle_sha256': record['bundle_sha256'],
            'inventory_digest': 'sha256:' + digest(canonical), 'release_packages': f['release_packages'],
            'asset_inventory': assets}
    spec = importlib.util.spec_from_file_location('fixture_stage_guard', ROOT.parents[2] / 'github-workflow-planning/assets/stage/.github/scripts/repo-init-stage.py')
    guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard)
    guard.validate(auth)
    # Output files are inert until deliberately installed. Never overwrite a
    # previously prepared output; the production fixture starts fail-closed.
    output.mkdir(mode=0o700)
    (output / 'artifact-policy.json').write_text(json.dumps(policy, sort_keys=True, indent=2) + '\n')
    (output / 'fixture-authorization.json').write_text(json.dumps(auth, sort_keys=True, indent=2) + '\n')
    adapter = '''#!/usr/bin/env python3\nimport json, os, pathlib, sys\ntry:\n    request = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")\n    if request != %r or os.environ.get("GITHUB_REPOSITORY") != %r or os.environ.get("GITHUB_REPOSITORY_ID") != %r:\n        raise ValueError("fixture identity mismatch")\n    data = pathlib.Path(".github/repo-init-stage/fixture-authorization.json").read_text(encoding="utf-8")\n    obj = json.loads(data)\n    print(json.dumps(obj, sort_keys=True))\nexcept (OSError, ValueError, KeyError, IndexError):\n    print("synthetic fixture authorization denied", file=sys.stderr)\n    sys.exit(1)\n''' % (request, policy['repository'], policy['repository_id'])
    (output / 'authorize').write_text(adapter)
    (output / 'authorize').chmod(0o755)
    (output / 'NOTICE').write_text('SYNTHETIC FIXTURE ONLY. Inputs and verifier output are assertions, not independently authenticated by this builder. Review before installation. The shipped bridge independently verifies artifact evidence at runtime. No release authority, target access, or admission fence is established.\n')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--reviewed-input', type=Path, required=True)
    p.add_argument('--verifier-output', type=Path, required=True)
    p.add_argument('--fixture-repository', required=True, help='independently verified dedicated repository owner/name')
    p.add_argument('--fixture-repository-id', required=True, help='independently verified numeric repository ID')
    p.add_argument('--output-dir', type=Path, required=True, help='new local review directory; never an active fixture path')
    args = p.parse_args()
    try:
        output = args.output_dir.resolve()
        if output.parent != ROOT / 'review-output':
            fail('output must be a new directory directly inside review-output')
        build(load(args.reviewed_input), args.verifier_output, output, args.fixture_repository, args.fixture_repository_id)
    except (ValueError, OSError, KeyError, TypeError, AttributeError) as exc:
        print('Fixture builder blocked:', exc, file=sys.stderr)
        return 1
    print('Inert synthetic fixture files prepared for human review; no independent authorization established.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
