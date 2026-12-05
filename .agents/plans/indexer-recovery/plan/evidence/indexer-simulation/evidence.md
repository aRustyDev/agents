# Indexer recovery simulation evidence

December 4, 2026. The run used the existing deterministic, in-process Indexer fixture. The [staging gate](../../index.md#gate-verify-indexer-recovery) remains open. The integrated run passed all eight local checks. Its sequence numbers are logical events.

| Check | Evidence |
| --- | --- |
| Polling pause and recovery | Baseline poll at sequence 2. The fixture removed only the credential at sequence 3. Heartbeat ticks 2 and 3 advanced, with two paused iterations and zero polls. The first poll after restoration was sequence 11. The queued fixture event was delivered at sequence 12. |
| Failed write and successful write-before-ack | Delivery 1 failed its upsert at sequence 14 and stayed pending with zero acknowledgements. Delivery 2 used the same event, tenant, document and version. The `index-writer` committed at sequence 19, then `indexer-reader` acknowledged at sequence 20. |
| Projection and search | The fixture's in-memory projection lookup returned `document-42` version 3 for `tenant-fixture` and an empty result for another tenant. Replaying the event left one correct projection. The gate still requires a staging tenant search response. |

[Integrated JSON trace](recovery-trace.json) · [Control exits](control-exits.txt) · [Fixture checksum](fixture.sha256)

The [readiness control](readiness.json) and [redelivery control](redelivery.json) each exited `0`. The [premature-ack control](premature-ack.json) exited `1` as expected and flagged the early acknowledgement. The [integrated recovery harness](run_recovery_simulation.py) exited `0`.

Run these commands from the saved `indexer-recovery` directory.

```sh
fixture=fixtures/indexer_simulation.py
evidence=plan/evidence/indexer-simulation
shasum -a 256 -c "$evidence/fixture.sha256"
python3 -B "$fixture" readiness
python3 -B "$fixture" redelivery
python3 -B "$fixture" premature-ack
python3 -B "$evidence/run_recovery_simulation.py" "$fixture"
```
