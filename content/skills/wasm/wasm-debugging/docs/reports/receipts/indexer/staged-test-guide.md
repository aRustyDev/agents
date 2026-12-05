# Indexer regression test

Run this test after changing how the skill depicts service operating criteria or traces writers. It uses the [Document Search design](application.md) and checks the generated production bundle in headless Chromium at 1440 px and 420 px.

## Run from a terminal

Use a signed-in Codex CLI, Python 3.10 or newer, and uv. Run these commands from this directory. Install the matching headless browser once per environment.

```sh
uv run --with playwright==1.58.0 python -m playwright install --only-shell chromium
uv run regression.py run
```

Stage the suite skill with `python3 microservices/shared/stage_skill.py microservice-seams <scratch>/microservice-seams` from the suite workspace, then run the commands in the staged `tests/indexer/` directory. Each run creates and prints a fresh temporary workspace, copies in only the design, and points Codex at the exact `SKILL.md` in that staged tree. The run leaves the workspace available for inspection and returns a nonzero exit code on a generation or verification failure.

## Run from a desktop session

Run `uv run regression.py prepare`. Open the printed workspace in Codex, submit the printed prompt, and wait for bundle generation to finish. Verify the resulting files with the following command. This command also works on existing Indexer fixture bundles.

```sh
uv run regression.py check "/path/to/generated/bundle"
```

The verifier exercises the build in temporary copies of the submitted bundle. To check an older Ready-only bundle against both criteria, first add its Healthy binding using the [operating criteria convention](../../references/diagram-output.md#build-operating-criteria-from-the-inventory).

## What the verifier checks

- A fresh `run` must publish a valid v1 seam manifest for Document Search in production. The `check` command can also exercise pages from envelope-free fixtures.
- Both service names must appear in the rendered deployment SVG. Each service needs its own visible Healthy and Ready criteria on its node, in a service card, or in a keyed table on the deployment page. Ingestion needs an advancing event-loop heartbeat and a usable document store and outbox. The Indexer’s heartbeat continues while idle or awaiting its credential. Polling requires a usable `SEARCH_INDEX_WRITE`, a reachable subscription and a reachable index store. It pauses on loss and resumes after recovery.
- In the inventory’s write-ownership table, Ingestion writes canonical documents and outbox entries on upload. Its outbox relay publishes the accepted event as `ingest-writer`. The Indexer upserts derived search records as `index-writer`. Verify the consuming `indexer-reader` acknowledges after the successful write as a distinct broker state change. It may share an inventory row when the actors and order are clear.
- The verifier matches fixture facts within the relevant service, criterion and writer record. An inventory mention cannot satisfy a missing diagram criterion. A grant listed elsewhere cannot satisfy a missing writer record. When a run fails, inspect the named service or write path in `deployment.html` or `index.md`. If a different rendering states the same facts, extend the recognizer and rerun the case. Reconcile the expected facts in [the verifier](regression.py) whenever the fixture changes.
- Exercise `svc-indexer.healthy` and `svc-indexer.ready` independently. For each, edit its display cell once in a fresh copy and run the builder. Verify the exact bound text, including punctuation after inline code, and the visibility of both fields in Chromium at both widths. Check the changed file set against the edited row's declared views and verify that the companion field stays byte-identical. A second build must preserve every bundle filename and byte.

