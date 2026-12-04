---
name: cloudflare-workers-release
description: Define, review, or implement a Cloudflare Workers release flow from Dev through Stage to Prod. Use when local or PR deployments, Flagship or OpenFeature targeting, and independently versioned components need to work together on one application hostname.
---

# Cloudflare Workers release flow

Inspect the app's Worker entrypoints, hostname routes, build configuration, bindings, and CI events. Identify which components ship independently, which combinations must work, and who can reach Dev and Stage. For a design request, deliver the proposed topology, release matrix, promotion and rollback steps, and validation checks. Apply repo or Cloudflare changes only within the requested scope.

## Reuse the Cloudflare skills

- Use [cloudflare](https://github.com/cloudflare/skills/tree/main/skills/cloudflare) to choose products. Use [wrangler](https://github.com/cloudflare/skills/tree/main/skills/wrangler) for Wrangler projects or [cf-cli](https://github.com/cloudflare/skills/tree/main/skills/cf-cli) for typed `cloudflare.config.ts` and new projects. Preserve the repo's existing tooling and verify commands against its pinned versions.
- Use [flagship](https://github.com/cloudflare/skills/tree/main/skills/flagship) for flag evaluation and management, or follow the [Flagship binding docs](https://developers.cloudflare.com/flagship/binding/) directly. Preserve an existing OpenFeature provider when it already supports the required targeting and value types.
- Use a regular ingress Worker for application requests. Use [gateway-workers](https://github.com/cloudflare/skills/tree/main/skills/gateway-workers) only for work that explicitly runs inside a Cloudflare One Gateway Forward policy.

## Route on one hostname

Give one ingress Worker the application hostname. Authenticate internal testers and authorize their target environment before evaluating flags. Resolve the chosen UI and API release labels to approved Worker targets. Resolve the data profile as an explicit capability of the selected API deployment. Use a known-good Prod combination as the public default. If an internal selection is invalid, use a known-good target within its data boundary or report it unavailable.

Use service bindings for a bounded set of independently deployed Workers. If a component's stable and candidate versions can safely share its bindings and tolerate version skew, consider a server-generated version override to that component over its service binding. If deployment must register many Workers dynamically, assess Workers for Platforms. Use a protected Worker Preview on a separate origin when a PR cannot safely run on the application origin. Read [routing and composition](references/routing-and-composition.md) to choose and describe the mechanism.

Select a tested combination as one JSON variant or by a release ID when UI, API, and data contracts are coupled. Evaluate independent flags only for slots that can be composed safely. Use stable targeting across page, asset, and API requests, and prevent shared caches from reusing responses across incompatible releases.

## Promote and verify

| Stage | Trigger | Acceptance criteria |
| --- | --- | --- |
| Dev | Local CLI for development and on-demand deployment. PR open, update, or reopen for CI deployment. | Isolated bindings by default. Trusted revisions can use the main hostname for authorized testers. Use separate Preview origins where needed. |
| Stage | Merge to the project's integration branch or its existing release-candidate trigger. | Validate an identifiable candidate with Stage bindings and the intended UI/API/data contracts. Record the source revision, build identity, and deployed target IDs. |
| Prod | The project's protected promotion workflow, after the required Stage checks. | Deploy the tested candidate with Prod bindings before exposing it through flags. Confirm the actual serving versions and keep a known-good combination available for rollback. |

Read [deployment and promotion](references/deployment-and-promotion.md) for CLI and CI choices, release sequencing, and rollback. Verify that anonymous traffic receives Prod, authorized testers get the intended composition, an invalid or unavailable selection is handled safely, and Prod state is reachable only through the intended data path.
