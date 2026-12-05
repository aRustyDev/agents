# Unexpected matrix failure handoff

The testing and debugging chats used the same frozen eleven-skill inventory as the adopted family run. The matrix classified the proposed row as an unexpected failure, the supplied negative control as an expected failure, and the baseline and restored positive as passing. The handoff and its executable matrix receipt were transferred byte for byte. [Gate receipt](receipt.json) · [Family verification](recorded-family-verification.json) · [Testing trace](producer-trace.json) · [Debugging trace](consumer-trace.json)

| Replay | `GET /health` | `GET /` | Assertion exit |
| --- | --- | --- | --- |
| Closest passing baseline | 200 `ready` | 200 `42` | 0 |
| Proposed configuration | 200 `ready` | 422, missing `fixture` import namespace | 1 |
| Repaired proposed copy | 200 `ready` | 200 `42` | 0 |

The first differing observation was the status of `GET /`. The module requires `fixture.increment`. The proposed host supplied `candidate.increment`. The repair changed only `vars.IMPORT_MODULE` to `fixture`. The input and bundled Wasm hashes matched across the replays. Each replay stopped its local runtime. [Received handoff](fixture/handoff.json) · [Executed matrix](fixture/matrix-receipt.json) · [Debugging receipt](debugging-result.json) · [Repaired configuration](proposed.repaired.json)

To replay the original rows, copy [the fixture](fixture) to a private project, install its locked dependencies with `npm ci`, and run the included replay script. These are the same replay instructions embedded in the matrix receipt. The proposed command exits 1 when it reproduces the unexpected status.

```sh
python3 replay.py baseline.json 200 42
python3 replay.py proposed.json 200 42
python3 replay.py negative-control.json 422
```

To check the repair, replace `proposed.json` in a second private copy with the [repaired configuration](proposed.repaired.json) and run the proposed command there. The updated evaluation and plan passed validation and the two-source handoff check. The missing-anchor control exited 1 as expected. [Published handoff check](handoff-checks/published-two-source-handoff.log) · [Missing anchor output](handoff-checks/relocated-broken-unexpected-handoff-anchor.log)
