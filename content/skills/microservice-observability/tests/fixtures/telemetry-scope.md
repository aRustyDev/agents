# Indexer telemetry sample

`indexer.jsonl` is a synthetic staging export of selected structured log records from one Ingestion instance and one Indexer worker. All timestamps are UTC. `service_id` values identify the emitting service. `worker_id` identifies the Indexer instance during the sample. `event_id` and `correlation_id` are preserved in selected message-related records. Each `attempt` is the broker delivery number for that event.

The sample covers 10:00:00 through 10:00:20 on December 4, 2026. It contains a polling pause, recovery, a failed write attempt, a retry, and settlement. The sampling configuration and completeness are unknown. No metrics, trace, exception tracker, audit sink, dashboard, or alert exports accompany the log sample. The seam fixture describes the expected production design. Its criteria are relevant to a staging review, and the staging export covers only the events shown here.
