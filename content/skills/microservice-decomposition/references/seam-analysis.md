# Seam analysis and inventory

## Establish the baseline

Identify the application, source revision when available, target environment, and scope. Follow representative client requests, background events, and timers from their entry points through the code or design. Identify the capability responsible for each operation, data read and written, transaction boundary, and external collaborator. Compare evidence from routes, consumers, types, schemas, migrations, deployment manifests, configuration references, tests, and supplied design material. Cite paths with line numbers or document sections wherever practical.

Distinguish a business capability with a meaningful responsibility and invariant, an internal block that implements part of a capability, and a service that can be deployed independently. Check runtime and release evidence before treating a directory, process, or job as a service. Record where the current architecture and the target differ. Mark each consequential claim as **Observed**, **Proposed**, or **Unknown**. For unknowns, record the impact and what would resolve them. Use **N/A** when a field genuinely does not apply.

Before recommending a boundary, trace writes in reverse. For each affected authoritative table, aggregate, stream, or other data set, locate its write paths across the in-scope sources. Include request handlers, consumers, scheduled jobs, administrative tools, backfills, and database triggers when present. Trace each path to its trigger, transaction, and owning service. In the inventory, record all known writers, proposed write authority, sources examined, and unresolved paths. Distinguish writers of a derived copy from writers of the original. If access to sources is incomplete, or the design leaves a consequential writer or owner unresolved, mark the affected decision **Provisional** and say what would settle it. [Database per Service](https://microservices.io/patterns/data/database-per-service.html)

In the inventory's write-ownership tables, give each documented write path or delivery settlement its own row. For a transactional outbox, trace the original data write, the outbox entry, the relay's publication to the named event channel, the consumer's derived write, and broker settlement where documented. Include the actual publishing, writing, or acknowledging principal in the corresponding row when known. For acknowledgement, name the consuming service that sends it and the broker that owns delivery state. If the consumer acknowledges after a successful write, state that ordering explicitly in the settlement row. Cross-check every mutation in the operation walkthrough against these rows. Grants and contract records can supply evidence for a row.

## Compare seams

Which subdomains benefit from separating? Which operations become harder when they do? Compare grouping and splitting using all ten forces below. Record the material effects and evidence, grouping immaterial or unknown forces where that keeps the decision readable. Open the individual article when its force drives or could overturn the decision. [Microservice Architecture](https://microservices.io/patterns/microservices.html) · [Force descriptions](https://microservices.io/post/architecture/2023/03/26/dark-energy-dark-matter-force-descriptions.html)

| Force | Evidence to examine |
| --- | --- |
| Dark Matter — [interaction simplicity](https://microservices.io/articles/dark-energy-dark-matter/dark-matter/simple-interactions.html) | Operations that would acquire remote steps, branches, or failure handling |
| Dark Matter — [interaction efficiency](https://microservices.io/articles/dark-energy-dark-matter/dark-matter/efficient-interactions.html) | Added round trips, fan-out, payload volume, and latency |
| Dark Matter — [local ACID transactions](https://microservices.io/articles/dark-energy-dark-matter/dark-matter/prefer-acid-over-base.html) | Invariants that must commit atomically, the current transaction scope, and allowable consistency windows |
| Dark Matter — [runtime coupling](https://microservices.io/articles/dark-energy-dark-matter/dark-matter/minimize-runtime-coupling.html) | Required remote dependencies, synchronous chains, failure propagation, and tail latency |
| Dark Matter — [design-time coupling](https://microservices.io/articles/dark-energy-dark-matter/dark-matter/minimize-design-time-coupling.html) | Shared schemas, cross-service changes, and releases that would need coordination |
| Dark Energy — [simpler components](https://microservices.io/articles/dark-energy-dark-matter/dark-energy/simple-components.html) | Whether separating capabilities reduces the scope engineers must understand and maintain |
| Dark Energy — [team autonomy](https://microservices.io/articles/dark-energy-dark-matter/dark-energy/team-autonomy.html) | Ownership and the ability to change, test, and release independently |
| Dark Energy — [faster deployment pipelines](https://microservices.io/articles/dark-energy-dark-matter/dark-energy/fast-deployment-pipeline.html) | Build and test scope, release frequency, and feedback time |
| Dark Energy — [technology flexibility](https://microservices.io/articles/dark-energy-dark-matter/dark-energy/multiple-technology-stacks.html) | Different stack needs or an independent upgrade path |
| Dark Energy — [different operational characteristics](https://microservices.io/articles/dark-energy-dark-matter/dark-energy/segregate-by-characteristics.html) | Distinct scaling, availability, security, or resource demands |

Follow each candidate's important operations end to end before settling on the grouping. Test the proposal against independent deployability, authoritative writes, and failure of mandatory collaborators. If a split changes consistency, document how the workflow preserves each invariant and handles partial completion. Treat a shared authoritative write or a required lockstep release as an unresolved design constraint until the design shows how it is addressed. Record the decisive forces and the evidence or change that would reopen the decision. [Richardson’s explanation of Dark Matter and Dark Energy](https://microservices.io/post/microservices/2021/11/30/dark-matter-dark-energy.html)

When measured delivery performance informs a boundary claim, link the applicable observations to the service and measurement period. Keep build/test duration and release performance distinct. [DORA delivery metrics](https://dora.dev/guides/dora-metrics/)

## Write the authoritative inventory

Use `index.md` as both the bundle index and the analysis record. Put scope, environment, diagram links, selected seams, and major unknowns near the top. Use headings or tables with explicit Markdown HTML anchors, for example `<a id="svc-stock"></a>`. Use stable slug IDs across pages and refreshes, with `app-` for the application and `req-`, `dom-`, `svc-`, `blk-`, `op-`, `int-`, and `dec-` for records. Give external actors, stores, and systems stable IDs when referenced and disambiguate collisions with their owner or parent. Preserve prior IDs for unchanged entities. Link upstream records by relative path and anchor. Cite the raw source path and section when there is no record ID.

Populate the four record types in the [inventory template](../assets/inventory.md). Use one canonical record per entity or contract and reuse its ID. Document separate transport legs, consumers, and grants under a shared contract when their behavior differs. Record grants as principal, action, resource, and scope. Use secret references and their purposes only.

For **Healthy**, identify the signal of progress, pass or degradation conditions, and appropriate failure response. For **Ready**, identify the prerequisites for accepting the service’s work and what pauses or resumes as they change. An idle consumer can emit a healthy heartbeat while waiting for its required write credential, with polling paused. The short pair shown in HTML comes from this record. [Liveness and readiness](https://kubernetes.io/docs/concepts/workloads/pods/probes/)

Show proposed checks, thresholds, ports, schema definitions, and placement as proposed when supported by the design. Label missing values as unknown. Keep proven observations traceable to their original sources.
