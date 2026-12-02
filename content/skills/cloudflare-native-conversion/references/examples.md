# Examples from prior conversion assessments

These examples show how to reason from a source contract. Verify current product behavior and the source version for each new assessment.

## Webhook delivery

Hook0 records owed delivery attempts when it accepts an event. The optional broker wakes delivery workers while the database retains the record that reconciliation reads. Map acceptance and attempt creation together. A useful PoC commits ingestion, interrupts the dispatcher before acknowledgement, and shows recovery without a duplicate durable attempt. Treat outbound HTTP compatibility as its own proof. [Upstream repository](https://github.com/hook0/hook0)

## cHook0f event list regression

The original roadmap had feature `F-005` and issue `W-010` for event and attempt history. It covered event detail and attempt cursor traversal. The event-list endpoint still lacked its own acceptance case. The revised Prototype plan gives `GET /api/v1/events/` its own fixture and assertion under W-010 / #10 and repeats it in the integrated gate W-011 / #12.

| Promise | Pinned evidence | Observable test |
| --- | --- | --- |
| List the most recent events for one application, including events with no matching subscriptions. | The API mounts a separate list handler and queries the event table. Detail retrieves a single event with its original payload. | Seed at least 101 own events with distinct receipt times, including a recent zero-match event, plus a newer foreign event. Call the event-list endpoint and compare the exact latest 100 own IDs in descending receipt-time order. Assert the zero-match ID is visible and the foreign ID is absent. Test base64 detail and tied attempt cursors separately. |

The inventory-to-issue and phase-to-issue links passed before this correction. The observable list assertion is what closes the gap. In a new book, give the case an ID such as `AC-010` and repeat its name and complete expected result under W-010’s acceptance criteria. Removing the list bullet while keeping the event-detail bullet should make the book check fail. Link the feature row to `phase/01-prototype/f-005-event-and-attempt-history.md` and the plan to the Prototype hub. [Pinned API handlers](https://github.com/hook0/hook0/blob/a86915abad97eab05f237788589ec094e7d7f23a/api/src/handlers/events.rs#L163-L231) · [Tracking issue #10](https://github.com/aRustyDev/cHook0f/issues/10)

Other cHook0f checks exercise both slash spellings of producer ingest with redirects disabled, and compare the stock clients' behavior for an ambiguous same-owner retry and a foreign event-ID collision. The foreign collision error is deliberate cHook0f behavior. Lifecycle fixtures distinguish a canceled delivery generation from a reversible dispatch pause. Check the registered routes and executable client logic, including how the client classifies 409 and on which retry it considers a duplicate successful. [Route registration](https://github.com/hook0/hook0/blob/a86915abad97eab05f237788589ec094e7d7f23a/api/src/app.rs#L349-L367) · [TypeScript classification](https://github.com/hook0/hook0/blob/a86915abad97eab05f237788589ec094e7d7f23a/clients/typescript/src/lib.ts#L905-L923) · [TypeScript retry](https://github.com/hook0/hook0/blob/a86915abad97eab05f237788589ec094e7d7f23a/clients/typescript/src/lib.ts#L1123-L1145)

For production C-013, cHook0f chooses independent, synchronously durable PostgreSQL WAL before acknowledging a write. W-018 / #19 takes a base backup, records later 201 receipts for matched and zero-match events outside the primary, loses the original primary, restores, and reconciles payload bytes and delivery state. A Queue wake-up contains only an attempt ID. Keep admission closed when acknowledgment durability or a complete restored timeline cannot be proved, and measure elapsed recovery against the pilot target. [Recovery drill issue](https://github.com/aRustyDev/cHook0f/issues/19)

## Graph authorization

SpiceDB checks need to observe a consistent graph revision, including the schema and relationship reads. Taking an independent store as a Durable Object ownership boundary can support a narrow port. A shared graph needs a separate snapshot and partitioning design. A minimal Go/Wasm-to-SQLite smoke test is evidence for the binding. Evaluating the upstream graph engine and verifying Watch replay require their own tests. [SpiceDB datastore interfaces](https://github.com/authzed/spicedb/tree/v1.57.1/pkg/datastore)

## Pipeline orchestration

ZenML has independently replaceable orchestrators and artifact stores. Exercise a stock client's small pipeline through a Workers orchestration slice and R2 before deciding whether to port the metadata API and its SQL semantics. Keep the runner and its native dependencies in the proof. Check cancellation, caching, and artifact reads through the normal client. [ZenML stack components](https://docs.zenml.io/concepts/stack_components)

## Identity and compatibility

The MaPi planning examples pin a shipped ZITADEL Nextgen edition, use published clients and conformance suites, and track issuer extensions explicitly. Model atomic or authoritative writes before splitting components. Separate the initial login proof, pilot capabilities, and parity hardening. A workstream's exit criteria can compare permissions, response and cookie behavior, retries, and audit side effects against the same source pin. [Pinned Nextgen release](https://github.com/zitadel/nextgen/releases/tag/v0.7.0)

## MaPi application roadmap

MaPi combines the ZITADEL login and Console frontend with Hydra for OAuth2/OIDC, Kratos for identities and sessions, Keto for resource authorization, and Talos for API keys. Its application book maps five gates to the component milestones that supply evidence. For example, the first Hydra issuer pilot uses Nextgen sessions. The later ZITADEL sign-in gate exercises Hydra and Kratos together on two origins. A passing issuer pilot supplies only the issuer portion of that later test. [Published application roadmap](https://github.com/aRustyDev/MaPi/blob/3bd9a4e772daddf3a17784cb3b3e314ff2b1332d/.agents/plans/mapi/ROADMAP.md) · [Milestone crosswalk and blocker register](https://github.com/aRustyDev/MaPi/blob/3bd9a4e772daddf3a17784cb3b3e314ff2b1332d/.agents/plans/mapi/docs/workstream-dependencies.md#component-milestones-by-application-gate)

| Application decision | Component evidence and tracking |
| --- | --- |
| Qualify the browser adapter | ZITADEL #217 consumes the Kratos flow, cookie, CSRF and origin contract from #216. The downstream issue stays in ZITADEL’s milestone. [ZITADEL #217](https://github.com/aRustyDev/MaPi/issues/217) · [Kratos #216](https://github.com/aRustyDev/MaPi/issues/216) |
| Qualify machine ingress | Talos #198 verifies the key and consumes Keto #205 for the tenant-scoped resource decision. Exercise a valid key with a denied resource and verify zero dispatch. [Talos #198](https://github.com/aRustyDev/MaPi/issues/198) · [Keto #205](https://github.com/aRustyDev/MaPi/issues/205) |
| Decide on rollout | Application #189 consumes the integrated operations and recovery results. ZITADEL’s rollback handoff #235 reaches rollout through recovery #188. Record that indirect path once. [Rollout #189](https://github.com/aRustyDev/MaPi/issues/189) · [Recovery #188](https://github.com/aRustyDev/MaPi/issues/188) |

The application’s `W-002` identifies #187. ZITADEL’s `W-002` identifies #217, with its own journal and marker slug `mapi-zitadel`. The latter manifest lives at `.agents/plans/mapi/zitadel/docs/github-issues.json`. Its browser adapter link resolves beneath `.agents/plans/mapi/zitadel/phase/`. The published snapshot reused 51 issues, with 221 links to 140 distinct phase plans, 74 within-manifest dependencies and 28 cross-workstream blockers. Those counts describe this release snapshot. [ZITADEL phase plan](https://github.com/aRustyDev/MaPi/blob/3bd9a4e772daddf3a17784cb3b3e314ff2b1332d/.agents/plans/mapi/zitadel/phase/00-baseline/c-002-identity-adapter.md) · [Publication record](https://github.com/aRustyDev/MaPi/commit/3bd9a4e772daddf3a17784cb3b3e314ff2b1332d)
