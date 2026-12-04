---
name: microservice-debugging
description: Diagnose a concrete failure or degradation across service boundaries. Trace the affected operation against a seam bundle, architecture bundle, or raw design and use logs, traces, metrics, profiles, or a reproduction to locate the first evidenced failure and verify a proposed fix.
---

# Microservice Debugging

Produce an evidence-backed diagnosis and a reproducible check or observable verification of the proposed fix. Establish the symptom, operation and environment, scope of impact, and time window where known. Gather the available runtime evidence and reproduction details. Proceed with a provisional diagnosis when a missing observation leaves plausible causes open.

## Trace the incident

1. Read the supplied architecture or seam index and follow its operation, service, interaction, and write-ownership records. Use the source sections of a raw design when there are no record IDs. Check that the baseline applies to the affected environment and version. Treat the design as expected behavior and compare it with what ran.
2. Use [Incident tracing](references/incident-tracing.md) to map the expected outcome and correlate the actual steps across the relevant caller, service, broker, datastore, and downstream boundaries. Build a compact timeline and identify the first evidenced departure. Track process health, readiness to accept work, and successful processing as independent observations. Follow the actor, principal, and order of writes and delivery settlement when they affect the symptom.
3. Compare material hypotheses. Give evidence for and against each one, any missing observation, and the smallest check that would distinguish it. Use [Profiling](references/profiling.md) when a specific CPU, allocation, or latency hypothesis warrants a capture. Label observed runtime evidence, synthetic reproductions, and inferences explicitly. Confirm a cause within the scope its evidence establishes. Keep unresolved causes provisional.
4. Describe the change or recovery to verify. Record the starting conditions, steps or signals to collect, and observable pass and fail conditions. Link implementation, instrumentation, or rollout as follow-ups when the request is for diagnosis.

## Publish the diagnosis

Follow [Diagnosis bundle](references/diagnosis-bundle.md) to read v1 or pre-v1 inputs and publish a v1 `evaluation` bundle with a diagnosis title and explicit `finding-` anchors. Each finding carries its evidence, conclusion, and verification or follow-up. The fresh default is `docs/microservices/debugging/diagnose/` in the active workspace. Honor an explicit preferred directory and take a numbered sibling if it is occupied. Validate the bundle and resolve its evidence and baseline links before reporting its actual path and any open evidence gaps.
