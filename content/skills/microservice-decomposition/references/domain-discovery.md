# Domain discovery

Use this reference when the available material leaves the system operations, business capabilities, or write ownership unclear. Put discoveries into the requirements, subdomain, and operation records in the inventory.

## Discover system operations

Start with an observable business outcome. Identify who or what initiates it, the command or query, success and failure outcomes, the entities it reads or writes, and the constraints on completion. Include external events and timers alongside user requests. Several endpoints or transports can invoke the same operation. Capture quality requirements as scenarios with a measurable outcome and an evidence source. Mark an unspecified target unknown. [Assemblage overview](https://microservices.io/post/architecture/2023/02/09/assemblage-architecture-definition-process.html) · [Defining system operations](https://microservices.io/post/architecture/refactoring/2023/07/27/assemblage-overview-part-1-defining-system-operations.html)

## Identify subdomains and writers

Group operations and entities by the business rules they uphold. Name the capability in domain language and record the invariant in a form someone can check. Use repository modules, release ownership, and team boundaries as supporting evidence. A subdomain can remain an internal block of a larger deployable. [Defining subdomains](https://microservices.io/post/architecture/2023/08/14/assemblage-overview-part-2-defining-subdomains.html) · [Defining a service architecture](https://microservices.io/post/architecture/2023/09/19/assemblage-part-3-whats-a-service-architecture.html)

To find secondary writers, start at the storage object. Follow mutation APIs and SQL back to callers, inspect database triggers and permissions, and match job registrations or consumer subscriptions to handlers. A write grant identifies a possible writer. A reachable write path or documented responsibility supports naming an actual writer. For example, if stock changes through both checkout and nightly reconciliation, trace both operations and their atomicity requirements before assigning stock to a service. If the reconciliation implementation is outside scope, document the gap and its effect on the proposed boundary.

## Optional EventStorming worksheet

Use this when interpreting workshop notes or when the user requests an EventStorming exercise. Capture one row per consequential event and preserve conflicting accounts as open questions. Label hypotheses and identify who or what could confirm them. [EventStorming](https://www.eventstorming.com/)

| Business event | Preceding command and actor | Rule, policy or follow-up | Affected state and writer | Open question and evidence |
| --- | --- | --- | --- | --- |
| {{past-tense event}} | {{trigger}} | {{invariant or next action}} | {{entity, candidate owner}} | {{uncertainty and source}} |

Transfer confirmed events and handoffs to operation records, invariants and writers to subdomain records, and material disagreements to the affected seam decision.
