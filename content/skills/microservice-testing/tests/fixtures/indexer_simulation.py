"""Exercise the Indexer contract with a deterministic in-memory simulation."""

import argparse
import json
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Event:
    event_id: str = "event-17"
    tenant_id: str = "tenant-fixture"
    document_id: str = "document-42"
    document_version: int = 3
    correlation_id: str = "correlation-17"


class IndexerSimulation:
    """Model the consumer, broker, bytes API, and index store in one process."""

    def __init__(self, *, premature_ack=False):
        self.event = Event()
        self.pending = True
        self.heartbeat = 0
        self.attempt = 0
        self.ready = {"credential": True, "subscription": True, "index_store": True}
        self.documents = {("tenant-fixture", "document-42", 3): b"fixture document"}
        self.index = {}
        self.fail_next_write = False
        self.premature_ack = premature_ack
        self.trace = []

    def record(self, action, **fields):
        self.trace.append({"sequence": len(self.trace) + 1, "action": action, **fields})

    def tick(self):
        self.heartbeat += 1
        self.record("heartbeat", tick=self.heartbeat)
        if not all(self.ready.values()):
            self.record("poll_paused")
            return
        self.record("poll")
        if self.pending:
            self.process_delivery()

    def process_delivery(self):
        self.attempt += 1
        context = {**asdict(self.event), "delivery_id": f"delivery-{self.attempt}"}
        self.record("delivered", actor="indexer-reader", **context)
        key = (self.event.tenant_id, self.event.document_id, self.event.document_version)
        document = self.documents[key]
        self.record("bytes_read", actor="indexer-reader", byte_count=len(document), **context)
        if self.premature_ack:
            self.acknowledge(context)
        if self.fail_next_write:
            self.fail_next_write = False
            self.record("write_failed", actor="index-writer", **context)
            return

        self.index[key] = {"event_id": self.event.event_id, "byte_count": len(document)}
        self.record("write_committed", actor="index-writer", **context)
        if not self.premature_ack:
            self.acknowledge(context)

    def acknowledge(self, context):
        self.pending = False
        self.record("acknowledged", actor="indexer-reader", **context)


def readiness_case():
    worker = IndexerSimulation()
    worker.pending = False
    worker.tick()
    for prerequisite in worker.ready:
        worker.ready[prerequisite] = False
        worker.record("prerequisite_lost", prerequisite=prerequisite)
        worker.tick()
        worker.tick()
        worker.ready[prerequisite] = True
        worker.record("prerequisite_restored", prerequisite=prerequisite)
        worker.tick()

    actions = [entry["action"] for entry in worker.trace]
    ticks = [entry["tick"] for entry in worker.trace if entry["action"] == "heartbeat"]
    expected_window = [
        "prerequisite_lost",
        "heartbeat",
        "poll_paused",
        "heartbeat",
        "poll_paused",
        "prerequisite_restored",
        "heartbeat",
        "poll",
    ]
    return worker, {
        "heartbeat_advances": ticks == list(range(1, 11)),
        "polls_only_while_ready": actions == ["heartbeat", "poll"] + expected_window * 3,
    }


def delivery_case(*, premature_ack):
    worker = IndexerSimulation(premature_ack=premature_ack)
    worker.fail_next_write = True
    worker.tick()
    pending_after_failure = worker.pending
    index_empty_after_failure = not worker.index
    worker.tick()

    delivery_trace = [entry for entry in worker.trace if "delivery_id" in entry]
    states = [(entry["action"], entry["actor"], entry["delivery_id"]) for entry in delivery_trace]
    return worker, {
        "failure_left_delivery_pending_and_index_empty": pending_after_failure
        and index_empty_after_failure,
        "event_identity_preserved": bool(delivery_trace)
        and all(
            all(entry[field] == value for field, value in asdict(worker.event).items())
            for entry in delivery_trace
        ),
        "redelivery_committed_before_acknowledgement": states
        == [
            ("delivered", "indexer-reader", "delivery-1"),
            ("bytes_read", "indexer-reader", "delivery-1"),
            ("write_failed", "index-writer", "delivery-1"),
            ("delivered", "indexer-reader", "delivery-2"),
            ("bytes_read", "indexer-reader", "delivery-2"),
            ("write_committed", "index-writer", "delivery-2"),
            ("acknowledged", "indexer-reader", "delivery-2"),
        ],
        "derived_record_written_and_delivery_settled": (
            len(worker.index) == 1
            and ("tenant-fixture", "document-42", 3) in worker.index
            and not worker.pending
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=("readiness", "redelivery", "premature-ack"))
    args = parser.parse_args()
    if args.case == "readiness":
        worker, checks = readiness_case()
    else:
        worker, checks = delivery_case(premature_ack=args.case == "premature-ack")
    passed = all(checks.values())
    print(
        json.dumps(
            {
                "case": args.case,
                "evidence": "simulated",
                "fault": {
                    "readiness": "remove each polling prerequisite independently",
                    "redelivery": "fail the first index write",
                    "premature-ack": "fail the first index write after deliberately premature acknowledgement",
                }[args.case],
                "status": "passed" if passed else "failed",
                "checks": checks,
                "trace": worker.trace,
                "derived_records": [
                    {
                        "tenant_id": tenant,
                        "document_id": document,
                        "document_version": version,
                        **value,
                    }
                    for (tenant, document, version), value in worker.index.items()
                ],
                "delivery_pending": worker.pending,
            },
            indent=2,
        )
    )
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
