# Published Microservice Seams Indexer verification

December 4, 2026. [Merged PR #936](https://github.com/aRustyDev/agents/pull/936) introduced the producer fixes in `5f46fac6`. The tested copy came from [main at `66892d5e`](https://github.com/aRustyDev/agents/commit/66892d5e433a2a6316534d28c22e0301166476dc). Its inventory keeps the write-ownership headings, its deployment table gives each service separately labeled Healthy and Ready cells, and its operating summaries place inline-code identifiers between words.

The staged runner, browser assertions, and application fixture matched the unchanged Skills workspace tests byte for byte. The published skill frontmatter and the archived v1 seam and planning manifests also passed validation.

## Fresh generation and strict check

`uv run regression.py run` exited `0` and generated a native v1 seam bundle with eight HTML views. The strict runner passed all four writer assertions, broker acknowledgement after the successful write, and both services' Healthy and Ready checks at 1440 px and 420 px. Separate edits to the Indexer's Healthy and Ready cells updated only their declared views and preserved the companion field. Both second builds were byte-identical. [Fresh strict-check log](indexer-run.log)

The generator's own browser inspection encountered a launch restriction. The outer strict runner completed its Chromium checks successfully. The attached log records that final assertion output with the temporary path shortened.

## Strict check on the saved archive

The unchanged checker exited `0` against the [saved seams bundle](../../seams/index.md), passing the same writer, settlement, viewport, and independent rebuild assertions. [Archive strict-check log](archive-check.log)

To repeat the checks, start at the repository root with the Codex CLI, uv, and the fixture's Playwright Chromium installed. The [Indexer test guide](../../../../content/skills/microservice-seams/tests/indexer/test-guide.md) lists the requirements.

```sh
repo_root=$(git rev-parse --show-toplevel)
work_dir=$(mktemp -d)
cp -R "$repo_root/content/skills/microservice-seams" "$work_dir/microservice-seams"
cd "$work_dir/microservice-seams/tests/indexer"
TMPDIR="$work_dir" uv run regression.py run > "$work_dir/indexer-run.log" 2>&1
TMPDIR="$work_dir" uv run regression.py check "$repo_root/microservices/indexer-recovery/seams" > "$work_dir/archive-check.log" 2>&1
```

These results verify the producer and its generated seam artifacts. The [staging gate](../../plan/index.md#gate-verify-indexer-recovery) remains open for runtime verification.
