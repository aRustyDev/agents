<a id="app-document-search"></a>
# Document Search Indexer recovery plan

Production is the target environment. Run verification in staging with separate resources, identities, and a test credential. Restore normal Indexer polling after a write credential becomes usable and verify that a queued document proceeds through indexing and settlement. The synthetic incident is test evidence for the polling pause and recovery through delivery. The credential trigger and processing after delivery remain open. [Design baseline](../seams/index.md#app-document-search) · [Synthetic capture](../incident.md#worker)

<a id="task-investigate-write-credential"></a>
### Identify the credential validation failure

- **Sources** — [Credential validation finding](../diagnosis/index.md#finding-indexer-admission) · [Indexer Healthy and Ready criteria](../seams/index.md#svc-indexer)
- **Sequence** — First.
- **Depends on** — None.
- **Owner** — Indexer maintainers.
- **Deliverable** — Evidence identifying the failing provisioning or validation mechanism. Request the gate and credential-provider records for `idx-1` on `indexer-r18` around 13:00:10 and 13:04:10 UTC on 2026-07-16, if available. Compare validation error subtype, credential version or refresh events, and contemporaneous subscription and store probes. Record identifying metadata only. Use a controlled reproduction if those records are unavailable.
- **Acceptance** — Evidence identifies which path made `SEARCH_INDEX_WRITE` unusable and explains how it recovered. If the evidence identifies a mechanism only in staging, record its scope and keep the synthetic incident trigger open. Select a correction once the mechanism is supported.

<a id="task-correct-write-credential"></a>
### Correct the affected credential path

- **Sources** — [Credential validation finding and follow-up](../diagnosis/index.md#finding-indexer-admission) · [Indexer credential and polling criteria](../seams/index.md#svc-indexer)
- **Sequence** — After the failure mechanism is established, before release verification.
- **Depends on** — [Identify the credential validation failure](#task-investigate-write-credential).
- **Owner** — Indexer maintainers.
- **Deliverable** — A targeted provisioning or validator change, selected from the investigation, and a staging reproduction with the fault and recovery steps documented.
- **Acceptance** — Repeat the diagnosed failure scenario on the candidate revision and confirm that the corrected path yields a usable credential. Capture the candidate revision, fault and restoration steps, readiness transitions, heartbeat, and poll audit for the gate.

<a id="gate-verify-indexer-recovery"></a>
### Verify Indexer pause, recovery, and delivery safety

- **Sources** — [Credential validation finding](../diagnosis/index.md#finding-indexer-admission) · [Processing and search recovery finding](../diagnosis/index.md#finding-indexer-processing) · [Indexer Healthy and Ready criteria](../seams/index.md#svc-indexer) · [Polling requirement](../seams/index.md#req-independent-scaling) · [Delivery safety requirement](../seams/index.md#req-delivery-safety) · [Indexing operation](../seams/index.md#op-index-document)
- **Depends on** — [Correct the affected credential path](#task-correct-write-credential).
- **Evidence to proceed** — Run the checklist below against the staging candidate. Attach timestamped readiness, heartbeat and poll records, and correlate the event, document version and delivery IDs across the broker, bytes API, index store and tenant search. All checks must pass.
- **Blocks** — Production rollout of the credential change.
- **Decision owner and status** — Open. The local simulation passed all eight checks on December 4, 2026. The staging run is pending and continues to gate production rollout.

#### Local simulation evidence

The [simulation report](evidence/indexer-simulation/evidence.md) and [integrated JSON trace](evidence/indexer-simulation/recovery-trace.json) document an in-memory run with logical event sequences.

| Area | Passed locally | Staging verification pending |
| --- | --- | --- |
| Polling pause and recovery | Credential loss paused polling with zero polls while heartbeat ticks advanced. Polling and delivery resumed after restoration. | Capture timestamped baseline polling, credential failure and Ready transitions on the candidate, continued heartbeat and zero polls during the pause, and poll recovery with the broker and store reachable. |
| Upload and publication | A seeded fixture event queued during the pause was delivered after polling resumed. | Upload a staging tenant document. Verify the canonical and outbox commit before its receipt, relay publication as `ingest-writer`, and delivery of that event after recovery. |
| Write-before-ack and replay | Delivery 1 failed and remained pending with zero acknowledgements. The same event was redelivered, committed at sequence 19, and acknowledged at sequence 20. Replay left one correct projection. | Verify the version-correct scoped bytes read, failed-write handling, redelivery, durable commit before broker acknowledgement for the successful attempt, and idempotent replay using the same event and version. |
| Tenant search visibility | The expected tenant and version appeared in the in-memory projection. The lookup for another tenant returned no record. | Query the staging search endpoint as the test tenant and confirm it returns the expected document and version. |

#### Staging verification

1. Confirm a successful poll with a usable test credential and reachable broker subscription and index store. Keep the broker and store reachable throughout the credential test. Make `SEARCH_INDEX_WRITE` unusable and verify Ready becomes false with reason `write-credential-unusable`. Verify the local-loop heartbeat advances and the poll audit records zero polls from readiness loss through restoration.
2. During the pause, upload a staging tenant document and record the receipt after the canonical document and outbox commit. Confirm the relay publishes `document.accepted.v1` to `documents.accepted` as `ingest-writer`. Restore a usable credential and verify Ready becomes true, polling resumes as `indexer-reader`, and the queued event is delivered.
3. Verify the scoped canonical bytes read serves the event’s tenant, document and version. Inject one failed upsert while readiness prerequisites remain usable. Verify zero acknowledgement for the failed attempt and observe redelivery. Confirm `index-writer` durably upserts the correct version before `indexer-reader` acknowledges the successful delivery. Replay the event and confirm the projection remains correct for the same event ID and version. Query search as the staging tenant and verify the document is visible.
4. Keep the gate open on a failed check or missing evidence. Record recovery elapsed time as an observation. The baseline leaves the recovery time and search freshness targets open.

After the gate passes, apply the verified change to the Indexer and monitor the same readiness, heartbeat, polling, and successful-write-before-acknowledgement signals. Halt rollout on a failed signal and revert the candidate revision or provisioning change to a verified usable configuration. Confirm resumed polling and check the affected backlog before continuing.
