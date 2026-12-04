<a id="app-field-reports"></a>

# Field Reports greenfield architecture

Field Reports will acknowledge a technician’s visit report only after the report and its receipt are durably committed. A separately scheduled export runtime will build supervisor CSVs asynchronously from a copy of accepted reports. Submission will depend on identity, authorization, and durable report storage. Its request path will have no dependency on export processing, export storage, or export progress.

This proposal covers first-release submission, receipt replay, and authorized CSV export. The requirements are the sole application evidence. No environment or source revision is specified. The source leaves report visibility rules, the CSV shape, capacity targets, and infrastructure choices open. [Field Reports requirements](../../../../requirements.md)

## Requirements

<a id="req-submit-report"></a>

### Accept a report durably

An authenticated field technician can submit a visit report. A successful receipt means the accepted report survives a process restart. [Requirements, “Submit a report,” line 5](../../../../requirements.md)

<a id="req-repeat-receipt"></a>

### Replay the original receipt

A retry with the same submission identifier returns the original receipt. Concurrent attempts and retries after a lost response must produce one accepted report and the same receipt. The identifier namespace is a proposed design choice. [Requirements, “Submit a report,” line 5](../../../../requirements.md)

<a id="req-export-csv"></a>

### Export authorized accepted reports

A supervisor can request a CSV of accepted reports and retrieve it after asynchronous completion. Every CSV row must come from an accepted report the requesting supervisor is authorized to see. [Requirements, “Export reports,” line 9](../../../../requirements.md)

<a id="req-upload-availability"></a>

### Keep uploads available during export disruption

Technicians can submit reports and replay receipts while export generation is paused, backlogged, or unavailable. Export failures and load must be bounded away from submission capacity. The source supplies no numerical availability target. [Requirements, “Export reports,” line 9](../../../../requirements.md)

<a id="req-first-release"></a>

### Operate with one team

One team will operate the first release. Platform, placement, storage technology, rollout process, and detailed operator assignments are open. [Requirements, “Operating constraints,” line 13](../../../../requirements.md)

## Responsibilities and state

<a id="dom-accepted-reports"></a>

### Accepted reports

The report store holds authoritative visit reports, the submitting principal, the authorization attributes needed for export, and the original receipts. Submission is the sole writer. Each accepted report and its receipt share one transaction and one durable idempotency record. Accepted reports are treated as immutable in the first release. [Submission runtime](#svc-submission) · [Receipt decision](#dec-durable-receipts)

<a id="dom-exports"></a>

### Exports

Export job state is authoritative for request ownership, progress, and the artifact available for download. The Export runtime owns its job records and their state transitions. Its read model and CSVs are derived from accepted reports. The projector is the only writer to the read model and its replication checkpoint. The CSV worker is the only publisher of completed artifacts. [Export runtime](#svc-export) · [Report replication contract](#int-report-replication)

<a id="svc-submission"></a>

### Submission runtime

The Submission runtime owns the technician-facing API and accepted-report writes. It depends on verified identity, an authorization decision, and a durable report-store transaction with uniqueness for `(technician_principal_id, submission_id)`. It has its own admission limits and storage connection budget. The first-release team is accountable for the API and report data. [Submission contract](#int-submit) · [Deployment](#deployment)

<a id="svc-export"></a>

### Export runtime

The Export runtime owns the supervisor-facing API, projector, and CSV worker. It depends on identity and authorization, access to committed report changes, and export-owned storage for jobs, the read model, and private artifacts. Control requests, downloads, replication, and CSV generation receive bounded concurrency and connection budgets. The first-release team is accountable for these contracts and for export recovery. [Export job contract](#int-export-jobs) · [Report replication contract](#int-report-replication) · [CSV download contract](#int-download)

## Operations and contracts

<a id="op-submit-report"></a>

### Submit or replay a visit report

1. Verify the technician’s credential and submission permission. Derive the stable principal from the verified identity.
2. Check the principal and submission identifier for an existing receipt. If one exists, return it without changing the stored report. Validate report content when accepting a new submission.
3. Atomically insert the report and receipt under the unique key. If another attempt wins the insert, resolve to the winning receipt. Respond after the winning transaction has durably committed.
4. On a lost response, timeout, or unknown commit outcome, the client retries with the same identifier. A committed attempt replays its receipt. If no attempt committed, a valid retry can accept the report.

<a id="int-submit"></a>

**Submission contract.** The Submission runtime owns HTTPS `POST /v1/reports`. The JSON request carries `submission_id` and the visit report. The receipt contains the stable `report_id` and recorded acceptance time. A first commit returns `201`. An authorized replay returns `200` with the original receipt body, including when the client resends different content under the same identifier. Invalid first submissions get a client error. Rejected credentials or permissions prevent access to receipt data. If a durable commit cannot be confirmed within the request deadline, return a retryable failure where possible. No success receipt is issued for an unconfirmed commit. [Report domain](#dom-accepted-reports) · [Receipt decision](#dec-durable-receipts)

<a id="op-export-reports"></a>

### Request, generate, and retrieve an export

1. Verify the supervisor’s identity and export permission. Persist a job owned by that principal before acknowledging the request. The supervisor can poll for status while it is queued or running.
2. A worker leases the job and records a committed report-store position at or after job acceptance as that job’s minimum cutoff. If the read model is still behind, the worker defers the job and releases the lease. Later attempts reuse that minimum. The worker generates from a consistent snapshot that covers it and records the position actually used.
3. Evaluate the requesting supervisor’s current report visibility against that snapshot through the [authorization contract](#int-authorization). Generate the CSV from the authorized rows. Write a private artifact with its row coverage, then atomically transition the job to `ready` with the artifact pointer and cutoff, conditional on still owning the lease. An authorized result with zero rows yields a header-only CSV.
4. On every download, verify job ownership, current export permission, and current permission for every included report. If authorization has changed and any row is no longer visible, deny the entire download. The supervisor can request a fresh export under the current policy.

<a id="int-export-jobs"></a>

**Job contract.** The Export runtime owns HTTPS `POST /v1/exports` and `GET /v1/exports/{export_id}`. The request includes a client-generated `request_id` scoped to the supervisor principal. A durable enqueue returns `202` with the job ID. Retries with that key resolve to the same job. The owner can read status `queued`, `running`, `ready`, or `failed`. A ready job provides the downloadable resource and cutoff. Temporary inability to store a job returns a retryable failure. Job lookup is restricted to the initiating principal.

The job store doubles as the durable work queue. A lease with an expiry and a fencing token controls completion. A crashed worker loses its lease and a new attempt can start. A late worker cannot publish a second result. Temporary failures in replication, authorization, or artifact writes leave the job eligible for bounded retries with backoff. Exhausted retries or a definitive permission denial produce a supervisor-visible `failed` state. Incomplete artifacts remain private. Cleanup can remove artifacts from expired attempts once they have no active lease or published reference. [Export domain](#dom-exports) · [Deployment](#deployment)

<a id="int-report-replication"></a>

**Report replication contract.** Submission owns the source contract for versioned committed report records. Version 1 supplies the report ID, committed source position, CSV source fields, and authorization attributes. The export projector has read-only access to committed history and the source position. Projection writes and checkpoint advance together. Replays upsert by report ID, and the checkpoint advances only across fully applied source positions. A worker may publish from a consistent snapshot only once it covers its requested source position without a gap. If the feed falls behind or its retained history is exceeded, stop generating CSVs until replay or a consistent rebuild restores coverage. Replication uses a bounded read budget and finite history retention so a stalled consumer cannot block report commits. [Runtime boundary decision](#dec-export-isolation)

<a id="int-authorization"></a>

**Authorization contract.** Server-side checks derive identity from verified credentials and require the appropriate action permission for submission or export. Export evaluates row visibility for the initiating supervisor using authoritative policy and the attributes policy requires. The worker’s service credentials allow it to read the export data, while the supervisor’s policy determines which rows reach the CSV. The download check covers the actual artifact membership, using stored report IDs or an equivalent coverage record when the policy supports it. When visibility depends on mutable attributes, the check uses their current authoritative values. Generation and download fail closed if a required decision is unavailable. A permission loss blocks future download requests even when the artifact remains in storage. [Visibility decision](#dec-export-visibility)

<a id="int-download"></a>

**Download contract.** The Export runtime owns HTTPS `GET /v1/exports/{export_id}/csv`. An authorized request for a ready job streams a private, UTF-8 `text/csv` artifact with a versioned column layout. The server takes the artifact reference from trusted job state. A pending job exposes status through polling. A known authorization denial blocks delivery, an authorization outage returns a retryable failure, and a missing artifact produces a retriable error for operator recovery. A partial transfer can be retried as a new request with a fresh authorization check. [Export job contract](#int-export-jobs) · [Authorization contract](#int-authorization)

<a id="deployment"></a>

## Deployment and rollout

Use one application release version and two independently schedulable runtime roles. Give both roles separately budgeted compute, request handling, and storage access. Restrict report-store writes to Submission and keep export jobs, data reads for CSV generation, and artifact delivery off the submission request path. The isolation also applies to shared ingress, identity and policy capacity, and source replication reads. A platform must support limits that protect Submission when Export is saturated. Where isolation cannot be enforced for a shared resource, give Submission dedicated capacity on that resource before release. [Runtime boundary decision](#dec-export-isolation)

Clients cross a public API boundary over authenticated HTTPS. State and artifact interfaces stay private. Submission has report read/write access. Export receives read-only access to the report feed and write access to export-owned stores. Artifacts are accessible to clients only through the authorized download operation.

Pause, scale, and restart Export independently. Initially coordinate code and schema changes as one release. Keep the report feed, stored receipts, job state, and schemas compatible with the prior runtime version during rollout and rollback. A rollback must preserve accepted records and receipt keys. In-progress jobs can resume through lease expiry if their stored versions remain readable. Environment layout, failover placement, infrastructure products, and rollout tooling remain open. [First-release team requirement](#req-first-release)

<a id="operating-criteria"></a>

## Operating criteria

| Role | Healthy | Ready | Recovery and signals |
| --- | --- | --- | --- |
| Submission | Request loop and bounded work continue to advance. A stalled loop or transaction handling that exceeds its deadlines triggers investigation and a restart if the process is stuck. | Admit submissions when identity and authorization work and the report store can confirm durable transactions. On dependency loss, return retryable unavailability and resume when those checks recover. | Track durable accepts, replay count, unknown commit outcomes, and write latency and failures. Verify receipt replay after recovery. |
| Export API | Status and download handlers advance within bounded deadlines. A stalled loop is a process failure. | Status and enqueue require authorization and job storage. Downloads also require artifact access and a current row-visibility decision. Dependency loss pauses affected requests until recovery. | Track admission errors and download failures alongside queue age. Enqueue and status can remain available when generation is stalled. |
| Projector and CSV worker | Checkpoint and lease loops tick. When runnable work is available, the applied position or job state advances within the agreed allowance. A stalled loop or missing progress under usable dependencies triggers investigation. | The projector resumes with feed access, a writable read model, and recoverable history. The worker starts generation only when job storage, policy, artifact storage, and a consistent snapshot are available. Paused components can continue reporting health while waiting for dependencies. | Track replication lag and gaps, oldest queued job, lease expiries, retries, and time to publish. Replay or rebuild after a replication gap and let expired job leases recover interrupted work. |

Request deadlines, retry budgets, alerts, recovery objectives, and the quantitative availability and freshness targets need agreement before rollout. Before release, exercise a lost submit response and simultaneous duplicate submits, an export outage and sustained export load during submissions, an interrupted worker with an expired lease, a gap in the export feed, and a permission change between generation and download. Verify one committed report per key, continued receipt delivery, a complete declared snapshot for each published export, and denial after permission is revoked. [Receipt requirement](#req-repeat-receipt) · [Upload availability requirement](#req-upload-availability) · [Export requirement](#req-export-csv)

## Decisions and open evidence

<a id="dec-durable-receipts"></a>

### Commit the report and receipt together

**Proposed.** Use one transactional write with a uniqueness constraint on the stable technician principal and submission identifier. Separate report and receipt writes would leave a recovery gap after partial success. One transaction puts the durable commit on the submission path and makes the result deterministic after retries. Keep the receipt and its key for the report’s lifetime. Review the identity namespace and retention design if retries must follow identity changes or extend past report deletion. Confirm the payload schema, stable principal model, and deletion or retry horizon before settling storage and API details. [Durable acceptance requirement](#req-submit-report) · [Receipt replay requirement](#req-repeat-receipt)

<a id="dec-export-isolation"></a>

### Isolate export execution and report reads

**Proposed.** Run background export work and CSV delivery in the export runtime against separately resourced export state. Generating from the primary report store would save a copy but couples query pressure and failures to report writes. The read model adds replication lag, rebuild work, and another copy to protect. Confirm a source-consistent cutoff, replay or rebuild capability, and bounded resource use against realistic report volume and allowed delay. Revisit the read model or release topology if the selected platform can prove equivalent isolation with a simpler read path, or if export load and operations outgrow the shared release. [Upload availability requirement](#req-upload-availability) · [One-team requirement](#req-first-release)

<a id="dec-export-visibility"></a>

### Check visibility during generation and download

**Proposed.** Treat report data as a snapshot with an explicit cutoff and evaluate policy again at download admission. Checking only at generation would allow a ready artifact to outlive the supervisor’s access. The second check adds a policy dependency and can require regeneration after a permission change. Confirm what grants visibility, which attributes or current data are authoritative, which CSV columns are permitted, and whether changes during an already admitted transfer must stop it. Current authorization is required at the start of each request under this proposal. Review the contract if the product requires a fixed request-time snapshot or immediate revocation during a transfer. [Authorized CSV requirement](#req-export-csv)
