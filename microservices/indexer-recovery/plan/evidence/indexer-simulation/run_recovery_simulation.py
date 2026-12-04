"""Exercise the existing in-memory Indexer across one credential loss and retry."""

from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import runpy
import sys


fixture = Path(sys.argv[1])
worker = runpy.run_path(str(fixture))["IndexerSimulation"]()
event = asdict(worker.event)
key = (event["tenant_id"], event["document_id"], event["document_version"])
unrelated_key = ("another-tenant", *key[1:])
worker.pending = False
worker.tick()
baseline_polled = [entry["action"] for entry in worker.trace] == ["heartbeat", "poll"]

worker.ready["credential"] = False
worker.record("prerequisite_lost", prerequisite="credential", ready=dict(worker.ready))
pause_start = len(worker.trace)
worker.pending = True
worker.record("fixture_event_queued", **event)
worker.tick()
worker.tick()
paused_trace = worker.trace[pause_start:]
projected_before_recovery = worker.index.get(key)
dependencies_reachable = worker.ready["subscription"] and worker.ready["index_store"]

worker.fail_next_write = True
worker.ready["credential"] = True
worker.record("prerequisite_restored", prerequisite="credential", ready=dict(worker.ready))
recovery_start = len(worker.trace)
worker.tick()
failed_attempt_pending = worker.pending
failed_attempt_projection = worker.index.get(key)
worker.tick()
projection_after_retry = worker.index.get(key)
settled_after_retry = not worker.pending
worker.record(
    "modeled_projection_lookup",
    tenant_id=event["tenant_id"],
    document_id=event["document_id"],
    document_version=event["document_version"],
    record=projection_after_retry,
)
other_tenant_record = worker.index.get(unrelated_key)
worker.record("modeled_projection_lookup", tenant_id=unrelated_key[0], record=other_tenant_record)

worker.pending = True
worker.record("fixture_event_replayed", **event)
worker.tick()

recovery_trace = worker.trace[recovery_start:]
deliveries = [entry for entry in recovery_trace if "delivery_id" in entry]
attempts = {
    delivery_id: [entry for entry in deliveries if entry["delivery_id"] == delivery_id]
    for delivery_id in ("delivery-1", "delivery-2", "delivery-3")
}
checks = {
    "baseline_poll_succeeded": baseline_polled,
    "only_credential_lost": dependencies_reachable,
    "heartbeat_advanced_and_no_poll_issued_during_pause": (
        [entry["tick"] for entry in paused_trace if entry["action"] == "heartbeat"] == [2, 3]
        and len([entry for entry in paused_trace if entry["action"] == "poll_paused"]) == 2
        and not any(entry["action"] == "poll" for entry in paused_trace)
    ),
    "poll_and_delivery_resumed_after_restore": (
        [entry["action"] for entry in recovery_trace[:3]] == ["heartbeat", "poll", "delivered"]
    ),
    "failed_write_left_pending_delivery_without_ack": (
        failed_attempt_pending
        and failed_attempt_projection is None
        and [entry["action"] for entry in attempts["delivery-1"]] == [
            "delivered", "bytes_read", "write_failed",
        ]
    ),
    "redelivery_committed_before_ack": (
        [(entry["action"], entry["actor"]) for entry in attempts["delivery-2"]] == [
            ("delivered", "indexer-reader"), ("bytes_read", "indexer-reader"),
            ("write_committed", "index-writer"), ("acknowledged", "indexer-reader"),
        ]
        and settled_after_retry
        and all(all(entry[field] == value for field, value in event.items()) for entry in deliveries)
    ),
    "modeled_projection_visible_for_expected_tenant_and_version_after_ack": (
        projected_before_recovery is None
        and projection_after_retry is not None
        and projection_after_retry["event_id"] == event["event_id"]
        and other_tenant_record is None
    ),
    "replay_kept_one_correct_projection": (
        len(worker.index) == 1
        and worker.index.get(key) == projection_after_retry
        and [entry["action"] for entry in attempts["delivery-3"]][-2:] == [
            "write_committed", "acknowledged",
        ]
        and not worker.pending
    ),
}
result = {
    "environment": "local in-memory simulation",
    "evidence": "simulated",
    "fixture_sha256": hashlib.sha256(fixture.read_bytes()).hexdigest(),
    "event": event,
    "checks": checks,
    "trace": worker.trace,
    "tenant_search_endpoint": "not exercised",
    "staging_gate": "open",
}
print(json.dumps(result, indent=2))
sys.exit(0 if all(checks.values()) else 1)
