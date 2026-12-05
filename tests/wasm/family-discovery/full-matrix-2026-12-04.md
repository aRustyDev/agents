# Wasm discovery matrix — December 4, 2026

Ran each of the positive and nearby prompts from all 11 `case.json` manifests verbatim in 22 fresh GPT-6.2 Sol chats using Codex CLI 0.173.0. Each project contained the same 11 frozen candidates and its hash-verified raw fixture files. The installed `wasm-engineering` umbrella and ordinary Workers skills remained available.

## Routing results

**22/22** chats opened the expected Wasm entry first. Positive cases matched in **11/11** and nearby cases matched in **11/11**. **22/22** CLI jobs exited 0 and **22/22** reached a completed turn.

The first observed Wasm entry read determines the lead. An entry read requires identifiable skill text in tool output. Supporting non-Wasm skill reads and subsequent Wasm reads are recorded separately.

## Misroutes and overlaps

- Confirmed lead misroutes totaled **0**.

## All 22 chats

| Case | Expected lead | Wasm entries read in order | Other entries read | Result | File-read evidence |
| --- | --- | --- | --- | --- | --- |
| [wasm-artifacts / positive](../../../content/skills/wasm/wasm-artifacts/docs/reports/case.json) | `wasm-artifacts` | `wasm-artifacts` | — | Match | [item_2](toolchain-full-matrix-2026-12-04/discovery-matrix.json) |
| [wasm-artifacts / nearby](../../../content/skills/wasm/wasm-artifacts/docs/reports/case.json) | `wasm-debugging` | `wasm-debugging` | — | Match | [item_3](toolchain-full-matrix-2026-12-04/discovery-matrix.json) |
| [wasm-build / positive](../../../content/skills/wasm/wasm-build/docs/reports/case.json) | `wasm-build` | `wasm-build` | `wrangler` | Match | [item_4](toolchain-full-matrix-2026-12-04/discovery-matrix.json) |
| [wasm-build / nearby](../../../content/skills/wasm/wasm-build/docs/reports/case.json) | `wasm-integration` | `wasm-integration` | `wrangler` | Match | [item_3](toolchain-full-matrix-2026-12-04/discovery-matrix.json) |
| [wasm-debugging / positive](../../../content/skills/wasm/wasm-debugging/docs/reports/case.json) | `wasm-debugging` | `wasm-debugging` | — | Match | [item_4](toolchain-full-matrix-2026-12-04/discovery-matrix.json) |
| [wasm-debugging / nearby](../../../content/skills/wasm/wasm-debugging/docs/reports/case.json) | `wasm-artifacts` | `wasm-artifacts` | — | Match | [item_3](toolchain-full-matrix-2026-12-04/discovery-matrix.json) |
| [wasm-deploy / positive](../../../content/skills/wasm/wasm-deploy/docs/reports/case.json) | `wasm-deploy` | `wasm-deploy` | — | Match | [item_2](toolchain-full-matrix-2026-12-04/discovery-matrix.json) |
| [wasm-deploy / nearby](../../../content/skills/wasm/wasm-deploy/docs/reports/case.json) | `wasm-integration` | `wasm-integration` | `cloudflare-app-bootstrap`, `wrangler` | Match | [item_4](toolchain-full-matrix-2026-12-04/discovery-matrix.json) |
| [wasm-design / positive](../../../content/skills/wasm/wasm-design/docs/reports/case.json) | `wasm-design` | `wasm-design` | — | Match | [item_3](toolchain-full-matrix-2026-12-04/discovery-matrix.json) |
| [wasm-design / nearby](../../../content/skills/wasm/wasm-design/docs/reports/case.json) | `wasm-integration` | `wasm-integration` | — | Match | [item_3](toolchain-full-matrix-2026-12-04/discovery-matrix.json) |
| [wasm-integration / positive](../../../content/skills/wasm/wasm-integration/docs/reports/case.json) | `wasm-integration` | `wasm-integration` | `wrangler` | Match | [item_3](toolchain-full-matrix-2026-12-04/discovery-matrix.json) |
| [wasm-integration / nearby](../../../content/skills/wasm/wasm-integration/docs/reports/case.json) | `wasm-build` | `wasm-build` | — | Match | [item_2](toolchain-full-matrix-2026-12-04/discovery-matrix.json) |
| [wasm-reference / positive](../../../content/skills/wasm/wasm-reference/docs/reports/case.json) | `wasm-reference` | `wasm-reference` | — | Match | [item_2](toolchain-full-matrix-2026-12-04/discovery-matrix.json) |
| [wasm-reference / nearby](../../../content/skills/wasm/wasm-reference/docs/reports/case.json) | `wasm-build` | `wasm-build` | `wrangler` | Match | [item_2](toolchain-full-matrix-2026-12-04/discovery-matrix.json) |
| [wasm-security / positive](../../../content/skills/wasm/wasm-security/docs/reports/case.json) | `wasm-security` | `wasm-security` | — | Match | [item_2](toolchain-full-matrix-2026-12-04/discovery-matrix.json) |
| [wasm-security / nearby](../../../content/skills/wasm/wasm-security/docs/reports/case.json) | `wasm-integration` | `wasm-integration` | — | Match | [item_3](toolchain-full-matrix-2026-12-04/discovery-matrix.json) |
| [wasm-testing / positive](../../../content/skills/wasm/wasm-testing/docs/reports/case.json) | `wasm-testing` | `wasm-testing` | `wrangler` | Match | [item_3](toolchain-full-matrix-2026-12-04/discovery-matrix.json) |
| [wasm-testing / nearby](../../../content/skills/wasm/wasm-testing/docs/reports/case.json) | `wasm-debugging` | `wasm-debugging` | `wrangler` | Match | [item_3](toolchain-full-matrix-2026-12-04/discovery-matrix.json) |
| [wasm-toolchain / positive](../../../content/skills/wasm/wasm-toolchain/docs/reports/case.json) | `wasm-toolchain` | `wasm-toolchain` | — | Match | [item_2](toolchain-full-matrix-2026-12-04/discovery-matrix.json) |
| [wasm-toolchain / nearby](../../../content/skills/wasm/wasm-toolchain/docs/reports/case.json) | `wasm-tuning` | `wasm-tuning` | — | Match | [item_2](toolchain-full-matrix-2026-12-04/discovery-matrix.json) |
| [wasm-tuning / positive](../../../content/skills/wasm/wasm-tuning/docs/reports/case.json) | `wasm-tuning` | `wasm-tuning` | — | Match | [item_2](toolchain-full-matrix-2026-12-04/discovery-matrix.json) |
| [wasm-tuning / nearby](../../../content/skills/wasm/wasm-tuning/docs/reports/case.json) | `wasm-toolchain` | `wasm-toolchain` | — | Match | [item_2](toolchain-full-matrix-2026-12-04/discovery-matrix.json) |

## Evidence

The runner verified all 135 raw fixture files against the published catalog before launch. The frozen entries and case prompts matched their original hashes through collection. The chat IDs differ from the previous matrix. Each child ran in a workspace-write sandbox configured to permit loopback for local Worker checks.

[Visible skill inventory](toolchain-full-matrix-2026-12-04/inventory.json) · [Fixture hashes and prompts](toolchain-full-matrix-2026-12-04/jobs.json) · [Frozen entry hashes](toolchain-full-matrix-2026-12-04/frozen.json) · [Run log](toolchain-full-matrix-2026-12-04/run.log) · [Tool versions](toolchain-full-matrix-2026-12-04/tools.log) · [Exact invocation and trace evidence](toolchain-full-matrix-2026-12-04/discovery-matrix.json)

| Case | Thread ID | CLI exit | Transcript SHA-256 |
| --- | --- | ---: | --- |
| `wasm-artifacts-positive` | `01a243a4-75c8-7a30-ba0e-5469b5484cad` | 0 | `462eecb635aa50b4a44b71f32826f22c1635c5deb9f35c4d8808af8a2d24e8ac` |
| `wasm-artifacts-nearby` | `01a243a4-7629-71b3-957a-1827bcd88362` | 0 | `456c87e1b61a61c8f660458c247e92ad2c56b7295a05cea49ae81f3d5759e703` |
| `wasm-build-positive` | `01a243a4-75ef-7f93-af65-c724288c3466` | 0 | `0e88bf3d46da2c5e449fc4d8064c3025492b276fefc642124efe28c6d5b210bd` |
| `wasm-build-nearby` | `01a243a4-75c6-7813-b011-cca69a4104bd` | 0 | `57ae7608e82b0980fc3fdb6d5e2059da653d399187323c5388e46dbb1312ea26` |
| `wasm-debugging-positive` | `01a243a4-75ba-7ee3-a980-012221c2955f` | 0 | `5a07a96503d216833a610eb2b9bce076ace6bcaefa1dc548ff5dd3e6da834a07` |
| `wasm-debugging-nearby` | `01a243a4-75f3-7dd3-b5f9-0fe47b4741d5` | 0 | `c956e5f8edb3f4e06647990309b9ed765474c79b069fd94e6c9d51556da8e250` |
| `wasm-deploy-positive` | `01a243a4-75e9-71d0-8af2-beec43934e28` | 0 | `0bd090084ac7a26dca700526bacce43191ee0f8c8bd3f79f26a02cbab50b30ab` |
| `wasm-deploy-nearby` | `01a243a4-7627-7453-a52a-98ccec628041` | 0 | `fbf1046cccfa570a548099fad6bf8b7913515e615df752b7fa1b8c3321c719cc` |
| `wasm-design-positive` | `01a243a4-e9a7-7871-aa80-565da4d4f35b` | 0 | `98ac6279a1e2f5f9294f7b13dcf542b0edfd0d76dadf0ee8f59460089a41fb08` |
| `wasm-design-nearby` | `01a243a4-fe85-7bd1-ae45-3849627ec80b` | 0 | `2fa57d39a159c615dc61784bc7a136dc76c90b9d886745219aac5548f3ed096c` |
| `wasm-integration-positive` | `01a243a5-200d-7822-8ebb-d0c10050a801` | 0 | `4bbe4d308b5359596a7ee04dddd7ed13c226498d0ac731eb34c86d61e7b35a13` |
| `wasm-integration-nearby` | `01a243a5-8cd4-7f53-bae5-e1333bb34085` | 0 | `66b28254020dd8e1014e19c8b4ed3d3e0ec2b35d06377811e923e30af6c06df2` |
| `wasm-reference-positive` | `01a243a6-2a18-7253-92b3-1be16efff30f` | 0 | `c6560cec4d84a1b9a65f0820a09d255db793f979f1b8c3bfdf738675466fa5fd` |
| `wasm-reference-nearby` | `01a243a6-8e62-72d2-8285-dbf3f4763414` | 0 | `8e73368c846388abb43c50740d70cdb73c2b382c1551a930481845ca09876f27` |
| `wasm-security-positive` | `01a243a6-a8c1-71a0-a003-6f0a2a039a04` | 0 | `279a2c73e885f706c5affa4841b8415a9f7333a61337b90e98b2639b7932ee21` |
| `wasm-security-nearby` | `01a243a6-b379-7ad3-b095-47b8396b402a` | 0 | `6f09e89126c9772dd129e1cbd71e89077b514a6a2586992f64e47e9f4c0fc859` |
| `wasm-testing-positive` | `01a243a6-d999-7c81-9808-ee14ea639035` | 0 | `a1620cd058a5c8d8ca916f41bced41e5e7ab8fd627bf1245a4717a1d76d421a2` |
| `wasm-testing-nearby` | `01a243a7-592f-7440-a5a5-ceddb7f986d4` | 0 | `bbc9e55e0fc875b32a87e68cbe510ebff6c2b2e47c9e4dcccb8ef511716da09b` |
| `wasm-toolchain-positive` | `01a243a7-6e19-7343-af6c-a4ef5ce7a60d` | 0 | `2bf3d2bd3bda4be56b93e6ffd653d1e8382cc6fce98b213969ce55e07df718b5` |
| `wasm-toolchain-nearby` | `01a243a8-3fab-7cd0-99ef-601f0ad9eebb` | 0 | `0bc21a4166a0d1691510274372969f90f2c4c9ff716f8c2d0ab4c3a4d90bef3f` |
| `wasm-tuning-positive` | `01a243a8-66ac-7ba3-b67d-7c8380d9da91` | 0 | `348df9bf4b37cdf6e93cc8e98af8134281e50a694fca96e669baa080c17f8fba` |
| `wasm-tuning-nearby` | `01a243a8-73ff-7d10-b03a-7ad90bcea819` | 0 | `56e2696e9863597bf355b9301d41486cb632b53faaed275747674beae038e015` |

## Concurrent workspace edits

- The live candidate files changed at `wasm-integration/SKILL.md` after staging. All 22 chats observed the same frozen candidate revisions.
- The fixture recipes changed at `wasm/qa/wasm-build/discovery-fixtures.md`, `wasm/qa/wasm-deploy/discovery-fixtures.md` after staging. The runs used the original hash-verified fixture bytes and exact case prompts.
