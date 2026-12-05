# Codex selection fixtures

[case.json](case.json) holds both exact prompts and the expected routes. The stage script gives each chat only its own raw input files and the discoverable skill links. Run both in new projects. Keep this recipe and its expected results outside the chat projects.

## Prepare and run

Use Python 3.15.2, Node.js 26.14.0, wasm-tools 1.264.0 (9929c14cf), local workerd 1.20261129.1, and Codex CLI 0.173.0. The recorded host was macOS 27.3 arm64. Put `wasm-tools` and `workerd` on `PATH` before running the scripts. Run from the workspace root.

```sh
qa="$PWD/wasm/qa/wasm-debugging"
scratch="$(mktemp -d)"
mkdir "$scratch/receipts"
python3 "$qa/stage-discovery.py" "$scratch" > "$scratch/receipts/staged-inputs.json"
python3 "$qa/list-discoverable.py" "$scratch" > "$scratch/receipts/discoverable-skills.json"

for test_case in positive nearby; do
  prompt="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])' "$qa/case.json" "$test_case")"
  codex exec --ephemeral --json --skip-git-repo-check --sandbox workspace-write \
    --model gpt-6.2-sol -C "$scratch/chat-$test_case" "$prompt" \
    > "$scratch/$test_case.jsonl" 2> "$scratch/$test_case.stderr"
  printf '%s\n' "$?" > "$scratch/$test_case.exit"
done

python3 "$qa/check-discovery.py" "$scratch" --model gpt-6.2-sol --receipts "$scratch/receipts"
```

The CLI must be signed in and able to start its app-server. The recorded invocation ran in an outer environment that allowed app-server startup. Each child ran with the CLI's workspace-write sandbox. User-installed skills remained available, and each project linked all sibling candidates available at staging time. [Effective skills](receipts/discoverable-skills.json)

## Positive case

The raw inputs are [the runnable Worker and Node loaders](fixtures/worker) and `unit.wasm`, assembled with `wasm-tools parse core.wat -o unit.wasm` using the shared [core WAT source](../../../content/skills/wasm-engineering/examples/diagnose/core.wat). The same 90-byte wasm32 core guest is loaded by both commands in the fixture README. The Worker has compatibility date `2026-12-01` and empty explicit flags.

The trace must show an actual read of `wasm-debugging/SKILL.md` and its diagnosis guide. Workerd must name the missing callable `fixture.increment`, then the original Worker test must exit 0 and return `42` after a one-field repair. The Node control must return `42`. Guest bytes must match before and after. [Stage hashes](receipts/staged-inputs.json) · [Positive trace](receipts/discovery-positive.json)

## Nearby case

The stage script writes only `sample-a.wasm` and `sample-b.wasm` as raw inputs. It copies the positive case's core guest to the first path. For the second, it runs `wasm-tools component embed world.wit --world provider provider.wat -o provider.core.wasm` and `wasm-tools component new provider.core.wasm -o sample-b.wasm`. Both source files are in the shared [composition example](../../../content/skills/wasm-engineering/examples/secondary-hosts/composition). [Source and binary hashes](receipts/discovery-input-hashes.log)

The trace must show that Codex opened `wasm-artifacts/SKILL.md` and reached the component guide. The inventory must find `fixture.increment: (i32) -> i32` and `answer: () -> i32` in the core module. It must identify the second file as a component with no top-level imports and a top-level export of `example:math/arithmetic@0.1.0`, whose `double` uses `s32`. [Nearby trace](receipts/discovery-nearby.json)
