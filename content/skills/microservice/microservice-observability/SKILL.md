---
name: microservice-observability
description: Design what to measure, review telemetry coverage, or implement instrumentation and operating configuration across microservices. Connect user outcomes and service behavior to logs, traces, metrics, SLOs, dashboards, alerts, and incident response.
---

# Microservice Observability

Choose the mode from the requested outcome. Use a seam or architecture bundle, raw design, existing instrumentation, or operational evidence as available.

| Mode | Use when | Deliver |
| --- | --- | --- |
| `design` | Deciding what to measure or how to operate a service | A `plan` with signal definitions, measurement and target decisions, operator workflows, and verification gates |
| `review` | Assessing existing coverage | An `evaluation` with findings tied to actual code, configuration, or runtime samples, the limits of each source, and checks that would close gaps |
| `implementation` | Adding instrumentation or configuration | Scoped changes and an `evaluation` of what was verified and what still needs evidence. Use a `plan` if the requested deliverable is proposed work. |

## Start from service behavior

1. Identify the application, environment, owner, and affected operations. Trace the user or business outcome from its trigger to the point where success is observable. Follow durable writes, cross-service and broker interactions, retries, and failure or recovery paths. For a supplied bundle, use the actual service, operation, and interaction anchors. For a raw input, cite the file and section. Record assumptions and ownership gaps.
2. Keep **Healthy** (local progress or liveness) and **Ready** (admission to work) distinct in signal definitions, APIs, and operator workflows. Follow the upstream criteria. For a worker that can stay healthy while intake pauses, define separate observations for heartbeat, admission state and pause reason, and work success or failure. Specify the pause and resume behavior on dependency loss and recovery.
3. Use [telemetry and instrumentation](references/telemetry.md) to define signals and correlation, review where evidence actually arrives, or add and verify instrumentation. Use [reliability targets and dashboards](references/reliability.md) to measure the outcome and build operational views. Use [alerting and incident workflows](references/incidents.md) to turn material symptoms into actionable responses and release gates. Read [Cloudflare Workers and WASM](references/cloudflare-wasm.md) when the scope includes those runtimes.
4. For review, tie each finding to the examined environment and time window. Distinguish configured coverage, observed records, proposed instrumentation, and coverage that remains unknown. For implementation, verify representative success, failure, and recovery where practicable through the normal entry points and telemetry destination. Report the environment, commands or queries, observed results, and unresolved checks.

## Publish the bundle

Follow the [bundle format](references/bundle-format.md). Validate v1 inputs. Read pre-v1 seam indexes and their links in place, keeping their paths, IDs, and Healthy and Ready display cells with their `seam:` markers intact.

Default to `docs/microservices/observability/<mode>/` in the active workspace. Honor an explicit destination. For a fresh run, reserve the chosen directory before writing, using the first free numbered sibling (`-2`, `-3`, and so on) if it is occupied. Compute links from the actual destination.

Title `index.md` for its purpose and put the evidence, definitions, decisions, and work in Markdown. Give reusable records explicit HTML anchors. Use `sig-` for signals and `gate-` for verification and rollout gates so a debugging or testing handoff can link to both. Retain upstream IDs for carried-forward records and link directly to the original records. Include every generated dashboard, alert, or runbook file that belongs to the deliverable. Write `bundle.json` after the listed files are ready.

Check the manifest, local source links, and fragments against the files on disk. Use `python3 <skill-dir>/scripts/validate_bundle.py <bundle>`. Report the actual bundle path and consequential evidence gaps.
