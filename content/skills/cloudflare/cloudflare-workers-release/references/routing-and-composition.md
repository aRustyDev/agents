# Routing and composition

## Choose how to reach each Worker

| Mechanism | Use when | Cloudflare behavior |
| --- | --- | --- |
| Named Workers and service bindings | A bounded set of stable, Stage, and candidate targets needs predictable routing or different bindings. | Each service binding addresses a named service. Deploy it before enabling traffic. Add or update the ingress bindings when changing which Workers are reachable. Keep a target's release fixed while a composition or rollback still references it. [Service bindings](https://developers.cloudflare.com/workers/runtime-apis/bindings/service-bindings/) |
| Native version overrides via a service binding | A component needs stable and candidate code under one Worker name, with resource access and fallback behavior safe for either version. | Build `Cloudflare-Workers-Version-Overrides` on the server using the downstream Worker name and full version ID. The version must be in the active deployment at the serving location, even if assigned 0%. An ignored override uses the deployment's traffic split. Cloudflare currently supports two versions per deployment. Verify actual version metadata and use dedicated named targets when the fallback would violate the route's contract or data policy. [Version overrides](https://developers.cloudflare.com/workers/versions-and-deployments/version-overrides/) |
| Workers for Platforms dispatch namespace | Frequent per-PR targets would otherwise require repeated changes to the ingress service bindings, and the account supports Workers for Platforms. | Publish candidates under controlled names in the dispatch namespace and look them up using an authorized registry entry. Give the namespace and its uploaded Workers only the data and egress access intended for their trust level. [Dynamic dispatch](https://developers.cloudflare.com/cloudflare-for-platforms/workers-for-platforms/configuration/dynamic-dispatch/) |
| Workers Previews | A PR needs an isolated deploy target or a separate browser origin. | Target the Preview over HTTP when composing with another Preview. A service binding to the same Worker or a matching Preview name still resolves to a deployed Worker. Protect private Preview URLs and verify their actual bindings. A Version URL runs an uploaded version using that version's production resources. [Compare workflows](https://developers.cloudflare.com/workers/previews/compare-workflows/) · [Multi-Worker Preview examples](https://developers.cloudflare.com/workers/previews/examples/#monorepo-with-multiple-workers) |

Treat code selection and environment capabilities as separate inputs to the design. A Stage Worker can run the same build as a Prod candidate while using different database, secrets, queues, and event triggers. An ingress flag cannot replace a Worker's D1 or other resource binding on a request. Define distinct API targets or an explicit data adapter with its own authorization and limited capabilities when data access needs to vary.

For internal service-bound targets, disable unnecessary public routes, `workers.dev` endpoints, and Version URLs. Where an HTTP target needs a reachable URL, authorize calls at that target as well. Test both the intended ingress path and direct access to candidate endpoints. [Worker routes and domains](https://developers.cloudflare.com/workers/configuration/routing/) · [Version URL settings](https://developers.cloudflare.com/workers/versions-and-deployments/version-urls/)

## Build a composition

Keep the registry in an existing release manifest or other trusted configuration. Map each allowed release label to the deployment identity and supported contracts, and keep authorized combinations scoped to an audience and environment. For a small application this can be a map in the router, with a string flag selecting one entry. A Flagship JSON variant can alternatively carry the labels directly, with the router checking the result against the registry. Use per-component flags for independently compatible slots and validate the final combination once.

An illustrative JSON variant for the requested mixed release is:

```json
{
  "ui": "ui-v1.2.3",
  "api": "api-v1.3.5-dev-foo-bar",
  "data": "db-prod"
}
```

This example requires an authorized data profile. For normal Dev, deploy `api-v1.3.5-dev-foo-bar` with a Dev database and select `db-dev`. To use the `db-prod` variant, first establish the permitted queries, tenancy, and write policy. For a read-only case, route through an approved data service that enforces those restrictions server-side and exposes only the permitted data, with no Prod database binding or credentials on the Dev Worker. Prefer seeded or sanitized nonproduction data when it satisfies the test. Test both the permitted read and rejected mutations, including indirect writes through service bindings, queues, scheduled tasks, or upstream APIs.

For each request:

1. Derive release eligibility from a verified session or identity. Use the authenticated environment or cohort, plus a stable user or session key, as flag context. Treat URL parameters or cookies as requests for a selection and validate them on the server. Protect the main hostname from unreviewed browser code. A tester-only route still shares the browser origin and can call same-origin APIs. Use a separate Preview origin, isolated authentication, and nonproduction credentials for untrusted builds.
2. Evaluate the release selection once and resolve it to allowlisted targets. Reject a client-supplied target URL, Worker name, or version override. Remove inbound routing and version override headers before forwarding and mint any required internal metadata from the authorized selection. Verify that client-supplied version or affinity headers cannot bypass routing on publicly reachable Workers, including where Cloudflare applies them before the Worker handler.
3. Route page and asset requests to the UI and API requests to the API using the same authorized release assignment. Keep the assignment stable for related requests through a verified session or a release-pinned asset path with content-hashed assets. Keep old assets available while already-loaded pages need them. Bypass shared caching for private and personalized responses. Where public variant responses are cacheable, include the release identity in the cache key.
4. On selection failure, serve the allowed baseline or fail within the authorized environment. For a stale or ignored downstream override, check the actual version in smoke tests and telemetry. Keep default and candidate versions compatible wherever Cloudflare can fall back. Do not replay a mutation against a second Worker when the first may have applied it.

Verify the public default, two different valid compositions, denied tester selection, invalid and missing flags, version mismatch, older HTML requesting assets, and cache isolation. Inspect the actual serving UI and API versions, the resolved data profile, and flag fallback reasons through authorized diagnostics or logs. [Flagship evaluation](https://developers.cloudflare.com/flagship/best-practices/) · [Version skew and static assets](https://developers.cloudflare.com/workers/versions-and-deployments/version-skew/)
