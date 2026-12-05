# Local Workers release and rollback rehearsal

This example uses the [complete Rust Worker with D1](../rust-worker-d1/README.md). Install Rust 1.100.1 with the Wasm target, wasm-bindgen CLI 0.2.130, and worker-build 0.9.0.

From the agents checkout, run:

```sh
python3 packages/tools/wasm/worker_p1.py release .cache/p1-receipts --install
```

The runner builds the fixture, dry-runs two Wrangler configurations, applies the D1 migration locally, and switches workerd from A to B and back to A. Each step checks `/version` and the workload separately. B takes a synthetic guest error path. Its captured log identifies the failing request, release, packaged Wasm digest, and execution stage. The D1 record written on B remains readable after restoring A.

The two configurations share their compiled Wasm bytes and use an isolated persistence directory. Rehearsal routes require the release variables injected by the runner. The receipt covers the local process and configuration switch. See the [release guide](../../../docs/refs/cloudflare/release-and-observe.md) for the Cloudflare version and deployment procedure.

## Rehearse two different guest builds

Install the dependencies above, run `npm ci` in `examples/rust-worker-d1`, and return to the skill root. Choose a new package directory for each run.

```sh
python3 packages/tools/wasm/staging_rollback.py local .cache/rehearsal-01 .cache/rehearsal-01-local.json
```

The preflight retains both compiled loaders, Wasm files, SQL migrations and a manifest under the package directory. It executes A against the base schema, adds B's nullable `records.writer` column, runs B's synthetic failure, writes a unique row with B, and restores the original A binary. It checks A's response and queries D1 independently for the row and its B-only marker. The receipt includes the request-correlated event, hashes and tool versions. [Local execution receipt](https://github.com/aRustyDev/agents/blob/96b9de3204d0a3f2724ea0995a79b25b2bd436b4/wasm-engineering/reports/worker-p0/staging-rollback-local.json)

## Authorized staging

Use a dedicated staging Worker with one active version at 100% and a dedicated empty D1 database. Probe through a private remote service binding or a protected HTTPS hostname. Both resource names end in `-staging`. Keep the maintenance window exclusive. For the private binding, deploy with public routes, workers.dev and preview URLs disabled. For HTTPS, confirm that Access covers every reachable endpoint, including aliases. Confirm that staging has no other consumers. The fixture deliberately exposes a record-writing route and a synthetic failure. The runner uses existing resources and routes.

1. Copy [the target template](staging/target.example.json) outside the skill. Record the Cloudflare account, Worker, D1 name and UUID, and currently active Worker version UUID. For private staging, replace the `hostname` field with `"probe_transport": "remote-service-binding"`. The runner uses the pinned Wrangler session to forward requests to the named deployed Worker. For HTTPS, supply the protected hostname. Review the A/B manifest, both SQL files and the evidence from the local run. Obtain approval covering the two uploads, 100% staging traffic switches, D1 migrations and test write, log capture, and rollback to **rehearsal A** as the final active version.
2. Use Wrangler credentials scoped to this staging account. If the hostname uses a Cloudflare Access service token, supply `CF_ACCESS_CLIENT_ID` and `CF_ACCESS_CLIENT_SECRET` through the execution environment. Provide credentials through the local credential mechanism. Keep the receipt and target free of secrets.
3. After approval, run the command below. It compares the prepared bytes and migration hashes, checks the remote D1 identity and empty schema, and confirms the approved previous version before migration. It verifies the uploaded versions' runtime settings and binding before shifting traffic. B's version-filtered tail must see a readiness request before the controlled error. A passing receipt records version and deployment IDs, traffic, guest hashes, the incident, and both the HTTP and SQL recovery observations.

```sh
python3 packages/tools/wasm/staging_rollback.py staging .cache/rehearsal-01 /path/to/staging-target.json \
  .cache/rehearsal-01-hosted.json --approved-worker wasm-rollback-staging
```

**Recovery.** On a failed probe the driver checks active traffic and restores the last verified version it owns. If execution is interrupted, use the receipt's saved version IDs and `wrangler deployments status --name WORKER --json` in the approved account. If B is still the sole active version, use `wrangler rollback A_VERSION --name WORKER --message "Restore rehearsal A"`. Verify 100% A, its digest and workload, then read B's row and query the writer column. Stop for an operator decision if traffic has changed independently. An ambiguous control-plane response or missing tail evidence leaves the run incomplete.

**Schema checkpoint.** Only the two reviewed migration digests pass the hosted gate. For a rename, drop, or type change, stop before applying SQL or moving traffic. Capture the D1 recovery bookmark or export, rehearse restoration into an isolated database, and verify reads *and writes* by A against the proposed schema. Prefer an additive migration followed by backfill and a later contract step. A Worker rollback leaves D1 at its current schema. Any database restore or cleanup needs a separate decision about post-checkpoint writes. The staging rehearsal deliberately retains the synthetic row and both migrations. [Cloudflare rollback semantics](https://developers.cloudflare.com/workers/versions-and-deployments/rollbacks/)

On December 3, 2026 the private service-binding run served A, B and restored A at 100% each. B returned the controlled 500 and wrote the marked row. A read it after rollback. A separate deployment and D1 query confirmed A remained active and both migrations were present. [Hosted receipt](https://github.com/aRustyDev/agents/blob/96b9de3204d0a3f2724ea0995a79b25b2bd436b4/wasm-engineering/reports/worker-p0/hosted-staging-rollback.json) · [Provisioning and final readback](https://github.com/aRustyDev/agents/blob/96b9de3204d0a3f2724ea0995a79b25b2bd436b4/wasm-engineering/reports/worker-p0/staging-provision.json)

## Mixed-version Rust rollout with D1

Start with the dedicated private staging target from the completed Rust A/B/A rehearsal, its original Rust A at 100%, and the expanded D1 schema. The runner reuses the two immutable Rust versions. It checks their guest digests, release variables, D1 binding, compatibility settings and public endpoint status before changing traffic. Install the pinned Wrangler dependencies in `examples/rust-worker-d1`.

```sh
uv run --locked python packages/tools/wasm/mixed_rollout.py preflight .cache/mixed-schema.json
uv run --locked python packages/tools/wasm/mixed_rollout.py hosted .cache/mixed-rollout.json \
  --preflight .cache/mixed-schema.json --target "$STAGING_TARGET" --approve-worker "$STAGING_WORKER"
uv run --locked python packages/tools/wasm/mixed_rollout.py verify .cache/mixed-rollout.json
```

1. Run the local schema control. A disposable Wrangler D1 receives the reviewed additive migrations. A renamed value column must trip the same schema gate that protects the hosted rollout. After restoring the column, query the original control row.
2. At 50/50, direct each synthetic write and read to its intended active version through the private service binding. Trace each method, path and unique request to the actual serving version. A writes one new key with a NULL writer marker under the older insert contract. B writes a separate key marked B. Each version must read both values while the split is active. Check both writer markers independently in D1.
3. Restore A to 100%. Read both rows through A and query D1 again. For the compatibility comparison, take A's deployed module bytes and bindings, keep its compatibility date fixed and enable only `legacy_module_registry`. Compare the two version readbacks and run the same identity, D1 lookup and invalid-write checks on A and on the candidate in successive single-version deployments. Recover A and read the new rows and the earlier rehearsal row.
4. Keep the receipt and the two synthetic rows. To resume recovery after interruption, use the following command with the original incomplete journal. It checks ownership of the active deployment before restoring A and records the current SQL rows. A completed comparison requires a full verified run.

```sh
uv run --locked python packages/tools/wasm/mixed_rollout.py recover .cache/mixed-rollout.json \
  --target "$STAGING_TARGET" --approve-worker "$STAGING_WORKER"
```

Cloudflare can ignore a version override while a deployment propagates. The receipt requires a matching trace for every scored probe, including the same-identity compatibility candidate. [Version overrides for service bindings](https://developers.cloudflare.com/workers/versions-and-deployments/version-overrides/)

The [December 3 mixed rollout receipt](https://github.com/aRustyDev/agents/blob/96b9de3204d0a3f2724ea0995a79b25b2bd436b4/wasm-engineering/reports/worker-p0/hosted-mixed-rollout.json) records the 50/50 deployment, both cross-reads and same-version reads, the independent D1 writer markers, and the isolated flag comparison. Both flag settings returned the Rust identity and retained D1 value with HTTP 200, and rejected an empty value with HTTP 400. A served both new rows after the final restoration.
