# Feedback Delivery design

## Ownership and contract

Feedback API owns authoritative feedback items. It accepts POST /v1/feedback and returns a receipt after commit. A notification worker reads accepted events and deduplicates delivery by event ID. Failed deliveries are retried three times, then held for operator review. The worker is Healthy while its loop heartbeat advances and Ready to consume when its subscription and sender are reachable.
