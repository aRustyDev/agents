# Distributed failures

Model the ordered transitions from intake through reads, writes, publication, and settlement. For each consequential boundary, identify the actor and principal, durable state, ordering or consistency scope, and observation point. Assert the resulting state and the absence of premature or duplicate side effects.

| Design condition | Fixture action and observations |
| --- | --- |
| Retry or redelivery | Inject a named failure at a specific attempt or boundary. Assert attempt count and identity, the allowed repeat point, and the final state after recovery. Use a clock or explicit synchronization to avoid timing races. |
| Idempotency and ordering | Repeat the same event or request with the same identity, then use a delayed or out-of-order version within the documented policy. Assert the durable record, applied version, and permitted side effects. Respect the defined ordering scope. |
| Partial failure and acknowledgement | Fail the downstream write and inspect unsettled delivery and durable state. Restore the write path, correlate the redelivery to the same event, and check durable success precedes acknowledgement. Check the identity that writes and the identity that settles. Use the contract's actual retry or terminal disposition. |
| Timeout, circuit breaker, or bulkhead | Exercise each configured mechanism. Control slow, failed, and concurrent work. Assert deadlines and retry budgets, breaker transitions and recovery probes, or resource isolation and unaffected work. Record gaps if policy or thresholds are missing. |
| Readiness loss and recovery | Establish an admitting baseline. Remove a documented prerequisite, observe Ready false and admission paused, then restore it and verify resumption. Exercise prerequisites independently where feasible. Check Healthy separately using the service's actual progress signal. A documented worker heartbeat may continue while polling is paused. |

Use fixed fixture identities and observe an ordered event stream or durable history. Capture keys such as tenant, logical event, version, attempt or delivery, and correlation ID where relevant. Record the injection point, clock/seed, dependency behavior, and reset procedure. Simulated evidence supports claims within the modeled boundary. Use real dependency integration to establish behavior that depends on its transaction, transport, identity, or runtime semantics.
