# Research and mapping

## Pin the source and trace the flows

Record the repository or service, edition, release and commit, and each materially different component pin. Inspect the existing target if supplied. Follow source and release documentation into deployed entry points, manifests, dependency graphs, API schemas, migrations, runtime configuration, conformance tests, and clients. Resolve release tags to commits, and validate each cited path and line range at the pinned commit before handing off. Use commit permalinks. Call out docs-only, internal, experimental, licensed, unimplemented, and explicitly excluded behavior where they affect the scope. Confirm shipped behavior through a reachable implementation or observable contract.

Inventory relevant API and UI entry points, AuthN and AuthZ, caches, controllers and reconcilers, GC, runners, schedulers, compiler or DSL paths, health checks, and webhooks. Include source languages, native dependencies, and runtime assumptions. For each store, establish data ownership, keys and partitioning, query and index shapes, consistency, atomicity, and retention. For public contracts inspect actual client calls and registered source handlers alongside schemas. Record input and output, errors, authentication, versioning, and what a client treats as success. For internal contracts record the invariants that constrain the port.

Trace a representative request, deferred job, and materially different failure or recovery path where applicable. Follow the actual order of auth, reads, commits, acknowledgement, handoff, and retry. Include the transaction boundary, duplicate and ordering guarantees, backpressure, coordination, hot partitions, and scaling input. Show a Mermaid flow where it clarifies these relationships. Mark observations as **verified** (source, docs, or named test), **inferred** (with rationale), or **unknown** (with a way to resolve it). Distinguish a documented limit, a local runtime observation, and a hosted measurement.

## Trace compatible behavior and lifecycle

Record each promise separately with its pinned client call, handler, schema when applicable, issue ID and acceptance check. Exercise relevant route and slash variants without automatic redirect following. Compare a fresh call, an ordinary duplicate, and a retry after an ambiguous response. Check which tenant owns the ID and what each client treats as success or failure. Verify list filters, order, bounds, tenancy and no-child records separately from detail, replay or child cursors. Label deliberate target behavior and give it its own observable assertion.

For disable, credential or approval revocation, pause, and resume, state what changes for newly submitted work, queued work, an in-flight operation, eligibility for successors or retries, and retained history before and after the control is lifted. Distinguish terminal cancellation from a temporary hold. Test late outcomes and stale wake-ups across the transition where relevant.

## Make acknowledgment and recovery a testable contract

For each acknowledgment, name what it commits, who can observe it, the authoritative state and any additional data required to honor it, and the failure class it covers. Specify RPO as the permitted lost-data window and RTO with a start and end condition. Capture downstream side effects separately. Distinguish process restart, queue loss and loss of the primary data store. A successful queue send or a recoverable outbox alone cannot substitute for recovery of an acknowledged write whose authoritative data is lost.

Select the minimum mechanism that meets the required fault model and budgets. A verified backup may meet a nonzero RPO. Stronger promises can require independently durable replication, WAL or a replayable acceptance record, with commit and acknowledgment ordering verified at the relevant failure boundary. Do not infer provider guarantees from a product name. For a promise that acknowledged writes survive primary loss, take a backup, record a later successful write receipt outside the system under test, lose the isolated primary, restore through the chosen recovery path, and reconcile the write and its required dependent state against the independent receipt. Verify payload and ownership, expected work and results, duplicates, and the declared RPO/RTO. A receipt is evidence of acknowledgment. The recovery mechanism must also retain enough state to reconstruct the write.

## Map required behavior to Cloudflare

For each significant component or contract, capture the source owner and invariant, recommended target owner and product, a plausible alternative if one exists, the semantic gap or tradeoff, and the check that would settle the choice. Preserve the shape of contracts clients need and call out intentionally changed behavior.

| Boundary | What to compare |
| --- | --- |
| Compute | Workers entry points and bindings, reused libraries or Wasm, incremental rewrite, and a Container or retained service for incompatible native dependencies, protocols, execution lifetimes, or network access. A Worker in front of an unchanged server is a hosting baseline. |
| Transactional state | A D1 database for relational queries and bounded transactions, SQLite-backed Durable Objects for per-key state and coordination, and the existing relational engine through Hyperdrive where its semantics or scale are required. Verify transaction scope, isolation, query support, hot-key throughput, and cross-partition reads. Hyperdrive retains the upstream database dependency. |
| Derived data and objects | Workers Cache or KV for appropriate cache and read-mostly data, and R2 for objects and archives. Verify staleness, invalidation, retention, object access patterns, and how indexes stay consistent with bodies. |
| Background work | Queues, Workflows, Cron, or Durable Object alarms according to ownership, retries, sequencing, time limits, and whether a recovered worker can resume from durable state. Distinguish dispatch from the authoritative record of owed work. |

Verify current Cloudflare product documentation for limits, availability, provisioned tiers, pricing, and compatibility. Estimate the workload using concrete drivers such as request or job rate, payload and state size, runtime duration, fan-out, or skew. Record uncertain inputs and their impact. Check licensing and dependency reuse where the design depends on it. [Storage options](https://developers.cloudflare.com/workers/platform/storage-options/) · [Workers limits](https://developers.cloudflare.com/workers/platform/limits/) · [Containers](https://developers.cloudflare.com/containers/)

## Map telemetry and define the first proof

Find the source's tracing propagation, metrics instruments or endpoints, structured logs, exporters, and operational signals. Follow synchronous and asynchronous boundaries where correlation or retry can be lost. For each meaningful signal, document the source location and sink, the target hook and destination, the correlation key or propagation strategy, and the observation that proves it arrived. Cover traces, metrics, and logs even when a category is absent or unknown. Keep operational telemetry distinct from product audit records when their durability or access requirements differ. Call out sampling, retention, cardinality, and secret or tenant data handling where relevant. [Workers observability](https://developers.cloudflare.com/workers/observability/)

Give a scoped verdict and say whether it depends on retaining a dependency, bounding the workload, or changing a contract. Propose one narrow vertical slice driven by the highest-risk uncertainty. Name the fixture, expected result, failure or restart case, and evidence that would select or rule out the design. Use local runtime or conformance evidence for local claims and schedule hosted checks for platform behavior that needs them.
