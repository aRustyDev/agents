# Incident tracing

## Establish the expected path

Start from the caller or trigger and the observable outcome that degraded. From the operation and interaction records, identify the intermediate success signals and the first boundary where each signal is knowable. A receipt can establish acceptance while a queued write or downstream effect still awaits processing. Check the documented consistency window before deciding whether a delay violates the contract. Link the affected service, operation, and interaction records at their original anchors.

For a queued write, follow the documented flow through original state and outbox commits, relay publication, delivery, dependent reads, the consumer write, and settlement. Record which service owns each data set and which actor and principal perform the mutation or acknowledgement, where known. For a write-before-ack contract, look for the successful commit and broker settlement for the same delivery attempt. Preserve the source's rules for retry, redelivery, and idempotency. Capture later outcomes separately from the initial failure.

## Build the actual timeline

Use a common time zone and record timestamp precision or known clock skew where it affects ordering. Join evidence on identifiers that survive each boundary. For example, use request and receipt IDs for acceptance, event and delivery IDs for publication and settlement, and tenant, document version, or worker revision to scope observations. An event may have multiple delivery attempts and separate producer and consumer traces. Keep aggregates scoped to their measured cohort and window. When a join is inferred, say what connects the records and where the chain becomes uncertain.

| Time or window | Boundary and correlation | Provenance and evidence | Result against expected behavior |
| --- | --- | --- | --- |
| Timestamp and zone | Operation step and relevant IDs | Runtime observation or synthetic input with a source link | Expected, first evidenced departure, downstream consequence, or unknown |

For missing spans, acknowledgements, or writes, distinguish a bounded negative observation from a telemetry gap. Check coverage, sampling, and the relevant attempt or time window before drawing a conclusion from silence. Record the last verified successful boundary and the earliest evidenced departure. If the intervening path was unobserved, identify the gap.

## Check the worker's operating state

Use the affected service's Healthy and Ready criteria from its inventory record. For older seam indexes, the display cells and their `seam:` markers identify the criteria and linked views. Read them in place.

| Signal | Evidence to look for |
| --- | --- |
| Healthy | The relevant process or local loop makes progress in the affected window. A heartbeat can advance while work admission is paused. |
| Ready | The applicable prerequisites hold and admission or polling can proceed. Correlate prerequisite loss and recovery with the gate decision and actual admission activity. |
| Processing | The specific request or delivery reaches its expected outcome. In an async write path, check commit, settlement, and any later user-visible effect independently. |

Successful polling establishes admission for the observed worker and attempt. A failed write after delivery is a processing departure. Check subsequent gate behavior separately if the same dependency can also affect readiness. Backlog growth and a healthy heartbeat alone leave stalled publication, paused admission, and failing processing open wherever the evidence supports those possibilities.

## Choose the discriminating check

For each material explanation, connect a predicted observation to the evidence that supports or weakens it. State what is missing and name the smallest scoped query, trace, or reproduction that would distinguish it. A useful check gives the time window, affected revision or worker, relevant join keys, telemetry source, and what each possible result would establish.

Distinguish the immediate failing boundary from an earlier trigger that may still be open. A synthetic reproduction can confirm a mechanism under its fixture conditions. A production attribution requires evidence tied to the affected operation and window. Cite credential identifiers and error reasons without recording secret values.
