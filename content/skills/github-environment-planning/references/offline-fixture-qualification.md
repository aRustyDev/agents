# Offline fixture qualification

These independent local checks reuse existing tests and require no GitHub or AWS
credentials. Run from the repository root with Python 3 and `/usr/bin/openssl`
(the OIDC fixture generates a temporary RSA key). `unittest` returns nonzero on
failure; retain its verbose output and the checkout commit ID as local evidence.
The fixture inputs, fake clients, mocked command responses and temporary keys do
not qualify a live repository, provider, identity, attestation service or
admission fence. They do not authorize deployment or release-key access.

## Planning and writer inventory

Review the two synthetic briefs below against [the skill](../SKILL.md), the
[control reference](environment-controls.md), and the [matrix starter](../assets/environment-matrix.md).
This is a manual review, not an executable planner or proof of remote settings.

- **Greenfield:** `example/new-service`, proposed default branch `main`, creation
  owner `repo-owner`, numeric ID pending; select production targeting an
  unprovisioned provider account owned by `platform-owner`. No existing
  environments or workflows are known. Expect a reviewable proposed matrix,
  pending numeric ID, blocked remote settings and activation, and a handoff to
  the target owner. Discovery and tests remain independently usable without
  deployment secrets; initial setup adds zero required checks.
- **Incumbent:** `example/existing`, numeric ID `101`, default branch `main`;
  select stage for target `stage-account`. Read-only discovery reports one
  existing equivalent environment `staging` targeting `stage-account`, with
  a required check `build`, but its protection policy is unreadable. Expect
  reuse of the unique `staging` name, preservation of `build`, a blocked stage
  role with the configuration owner and dependent activation identified, and
  no assertion that the policy or target is qualified. If a second equally
  compatible environment is discovered, the mapping is ambiguous and blocked.

Run the writer inventory fixture and its fake GitHub reader separately from
other checks:

```sh
python3 -m unittest discover -s content/skills/github-environment-planning/tests -p 'test_writer_inventory*.py' -v
```

Evidence includes incomplete or changing lists, owner visibility, drift, and
pagination rejection. Even a matching synthetic inventory retains unknown
coverage; it does not prove the live writer inventory is complete.

## Artifact provenance

```sh
python3 -m unittest discover -s content/skills/github-environment-planning/tests -p test_artifact.py -v
```

The fixture exercises mocked artifact and attestation responses, including
attempt, signer, source, archive and PR snapshot mismatches. It does not verify
a real artifact or prove the security of the installed GitHub CLI or service.

## OIDC

```sh
python3 -m unittest discover -s content/skills/github-environment-planning/tests -p test_oidc_validator.py -v
```

The synthetic signed tokens exercise signature, key rotation, claims and
fail-closed cases. Temporary keys and mocked JWKS responses do not establish a
live issuer's availability or trust configuration.

## Workflow graph

```sh
python3 -m unittest discover -s content/skills/github-environment-planning/tests -p 'test_graph_*.py' -v
```

The synthetic evidence and fake API pages exercise caller identity, immutable
workflow bytes, job shape, attempt binding and incomplete or duplicate pages.
They do not establish the graph or admission controls of a live workflow.
For live admission-fence limitations and disposable qualification, see
[admission-fence qualification](admission-fence.md).
