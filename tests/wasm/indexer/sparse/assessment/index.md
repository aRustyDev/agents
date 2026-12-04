<a id="app-feedback-delivery"></a>

# Feedback Delivery design assessment

The design partially meets three dimensions and leaves independent deployment unscored. The first revision should define how accepted events reach the worker after a feedback commit. A publication failure in that interval could leave a caller with a receipt and prevent the worker from sending a notification.

This assessment covers feedback submission, accepted-event consumption, notification delivery, and operator review as described in the “Ownership and contract” section. The source supplies design intent. Environment, source revision, implementation, and runtime evidence are unspecified. [Feedback Delivery design](../design.md#ownership-and-contract)

## Scores

| Dimension | Rating | Basis |
| --- | --- | --- |
| Boundary and data ownership | 1 — partially meets | The Feedback API owns authoritative feedback. The worker handles delivery and event-ID deduplication. Accountable writers for publication, delivery status, and held items are unspecified. [Ownership finding](#finding-delivery-state-ownership) |
| Contracts and failure behavior | 1 — partially meets | The API commits before returning a receipt. The worker consumes accepted events, deduplicates by event ID, retries failed deliveries three times, and holds unresolved deliveries for review. Publication recovery, event schema and settlement, and replay guarantees remain open. [Publication finding](#finding-commit-to-event-publication) · [Delivery finding](#finding-delivery-retry-and-replay) |
| Independent deployment | Insufficient evidence — unscored | The API and worker have distinct responsibilities. Release units, deployment configuration, shared-state constraints, and compatibility during rollout and rollback are unspecified. [Deployment finding](#finding-independent-release-evidence) |
| Operability | 1 — partially meets | The worker has distinct Healthy and Ready conditions and a path to review after retries. The design leaves thresholds, dependency-loss and recovery behavior, backlog visibility, and operator actions unspecified. [Operability finding](#finding-operating-and-recovery-criteria) |

Assessed coverage is **3 of 4 dimensions**. The total is **3 of 6 points** across the scored dimensions.

## Operation and state trace

<a id="op-submit-feedback"></a>

### Submit feedback

A caller sends `POST /v1/feedback`. The Feedback API owns and commits the authoritative feedback item, then returns a receipt. The request and receipt schemas, authorization, error responses, and handling of a caller retry after a lost receipt are unspecified. The design mentions accepted events for downstream consumption and leaves their producer, publication trigger, and recovery path unspecified. [Feedback Delivery design](../design.md#ownership-and-contract)

<a id="op-deliver-notification"></a>

### Deliver a notification

An accepted event triggers the notification worker through its subscription. The worker uses the event ID to deduplicate delivery and depends on a reachable sender. Failed deliveries receive three retries and are then held for operator review. The event schema, sender acceptance semantics, broker settlement, and review or replay outcome are unspecified. Delivery bookkeeping and held items are downstream of the authoritative feedback write. Their persistence and writer responsibilities are open design questions. [Feedback Delivery design](../design.md#ownership-and-contract)

## Findings and recommended revisions

<a id="finding-commit-to-event-publication"></a>

### High · A committed item needs a recoverable path to publication

**Dimension and impact.** Contracts and failure behavior. If event publication can fail after the feedback commit, a caller could receive a receipt for feedback that never reaches the notification worker. The design establishes the order of commit and receipt and says the worker reads accepted events. It leaves the publication owner and the handling of a failure between commit and publication unspecified. [Submit feedback](#op-submit-feedback) · [Feedback Delivery design](../design.md#ownership-and-contract)

**Revision.** Assign publication ownership and define a durable handoff. For example, commit an outbox record with the feedback item and have its owner retry publication with the same event ID. Specify the event producer, schema and version, identity, delivery guarantee, and authorized participants. Define the API request and receipt shapes, authorization and failure responses, and the result of retrying a submission after the original receipt is lost. Verify recovery from a crash after commit and before publication and from a crash after publication and before recording its completion.

<a id="finding-delivery-retry-and-replay"></a>

### High · Delivery needs a defined outcome after an ambiguous send

**Dimension and impact.** Contracts and failure behavior. An event ID supports deduplication. If the sender accepts a send and the worker loses the response or crashes before recording the result, the eventual delivery outcome depends on the sender and settlement contracts. Retrying could send a duplicate, and settling early could lose a delivery. The design specifies three retries and operator review, while sender confirmation, settlement timing, and replay semantics remain open. [Deliver a notification](#op-deliver-notification) · [Feedback Delivery design](../design.md#ownership-and-contract)

**Revision.** Define when delivery is considered successful, how that result is persisted, and when the subscription message is acknowledged or made eligible for redelivery. Specify the timeout, retry schedule, retryable failures, and durable hold after the three retries. Define how timed-out sends are reconciled and whether the sender can honor a stable idempotency key derived from the event ID. Define how an operator can inspect and safely replay a held item using the same event identity. Verify redelivery after sender acceptance and a worker crash, and verify recovery when the dependency returns with both queued and held items present.

<a id="finding-delivery-state-ownership"></a>

### Medium · Assign writers for delivery and review state

**Dimension and impact.** Boundary and data ownership. The Feedback API has explicit ownership of feedback items. The worker has explicit responsibility for delivery and deduplication. The design leaves ownership of event publication records, deduplication and retry state, and held items unspecified. Unclear write permissions or recovery responsibilities could make concurrent retries and operator actions disagree about delivery status. [Submit feedback](#op-submit-feedback) · [Deliver a notification](#op-deliver-notification)

**Revision.** Name the accountable owner and permitted writers for each state transition. A proposed split is to assign feedback and any outbox record to the Feedback API boundary and delivery outcomes, retry state, and held records to the worker boundary. Define how operator actions request a transition through the delivery owner and how concurrent attempts are reconciled.

<a id="finding-operating-and-recovery-criteria"></a>

### Medium · Define dependency recovery and stalled-delivery signals

**Dimension and impact.** Operability. The worker is Healthy while its loop heartbeat advances and Ready to consume when its subscription and sender are reachable. Those criteria leave open how consumption responds to lost dependencies, how long it takes to detect a stalled loop, and how an operator discovers a backlog while the heartbeat still advances. The API’s own criteria are unspecified. [Feedback Delivery design](../design.md#ownership-and-contract)

**Revision.** Preserve the worker’s Healthy criterion and define its maximum heartbeat age and failure response. Specify how Ready checks subscription and sender reachability, when new consumption pauses or resumes, and how in-flight deliveries settle during dependency loss. Define API Healthy as observable request-loop progress and API Ready around the ability to commit feedback and any required durable handoff. Set thresholds and response owners for event publication lag or oldest pending publication where applicable, subscription backlog age, and held deliveries. Define how operators inspect held items and record replay or closure.

<a id="finding-independent-release-evidence"></a>

### Medium · Independent deployment requires release evidence

**Dimension and impact.** Independent deployment. The design identifies logical API and worker roles. It supplies no release or runtime units, deployment topology, data migration ownership, or compatibility policy. The effect of releasing or rolling back either participant while the other stays on its existing version is therefore unknown. [Feedback Delivery design](../design.md#ownership-and-contract)

**Evidence to close.** Supply the intended release units, relevant environment configuration, and any shared storage or infrastructure that coordinates changes. Document compatibility for producer and consumer versions on rollout and rollback, including queued and held events, and specify migration and rollback order if shared state requires one. Exercise mixed-version delivery in both rollout orders and after rollback.
