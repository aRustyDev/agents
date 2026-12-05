# WASM Engineering skill context

Pair this file with [the build prompt](wasm-engineering-prompt.md). The original seed URLs are preserved in the appendix, so the two files can be attached to a new chat together.

## Audience and scope

This skill serves an agent helping an engineer choose a Wasm toolchain, integrate a module with a Worker, diagnose build or runtime issues, or measure whether Wasm improves a workload. Route each answer by the user's task and runtime.

Verify these primary workflows independently.

1. Standard Go or TinyGo → Wasm → JavaScript/TypeScript Worker.
2. Rust → Wasm → JavaScript/TypeScript Worker.
3. Rust → complete Cloudflare Worker.

For each workflow, document the compiler target, imports and exports, generated glue or runtime requirements, build and bundle commands, host constraints, and a smoke test. Track browser, Node.js and other JavaScript runtimes, standalone Wasm runtimes, WASI, and component/WIT advice under the applicable host. For example, Cloudflare documents Wasm SIMD support and a single-threaded Workers runtime. Browser `SharedArrayBuffer` guidance belongs with the browser workflow. [Workers Wasm runtime](https://developers.cloudflare.com/workers/runtime-apis/webassembly/) · [Wasm in Workers JavaScript](https://developers.cloudflare.com/workers/runtime-apis/webassembly/javascript/) · [Rust Workers](https://developers.cloudflare.com/workers/languages/rust/)

Secondary content includes C/C++ with Emscripten, Zig, AssemblyScript, Python, and .NET. Prioritize cross-language concepts that support a decision or diagnosis. This includes binary format and WAT, imports and exports, ABI and memory ownership, ESM and WIT bindings, sandbox boundaries, size optimization, startup, steady-state performance, profiling, and observability. Treat browser ML, persistent storage, media, plugins, and desktop workloads as use-case references for the relevant hosts.

## Working layout

Use `<skill>/docs/refs/` for the OKF corpus and keep the distilled entry pages directly linkable from `SKILL.md`. The proposed topic folders include `docs/refs/cloudflare/`, `docs/refs/guides/`, and `docs/refs/wasm/`. The `tools/` and `design/` reference sections are under `docs/refs/wasm/`. Keep executable helpers under `<skill>/tools/`. mdBook can use the same reference content through `SUMMARY.md` where needed.

One local OpenLore docset can serve and graph the complete reference corpus. Use the skill root as its served source root, and declare the real access grants required by the deployment.

```json
{
  "docsets": {
    "references": {
      "paths": ["/docs/refs"]
    }
  }
}
```

OpenLore serves the shared corpus. QMD provides lexical and semantic retrieval over the corresponding local Markdown. [OpenLore with Codex](https://openlore.sh/docs/codex/) · [QMD](https://github.com/tobi/qmd)

## Run the lore_okf checks

From the `lore_okf` repository root (`/Users/asmith/Documents/ChatGPT/OKF` on the original machine), run the included WASM navigation fixture.

```sh
uv run python -m lore_okf --config tests/wasm/lore.json audit --bundle /wasm
```

See the README for `graph`, `backlinks`, `orphans`, and `stats`. Pass `--config` and `--source-root` before the subcommand. `backlinks` reports each reference occurrence and its 1-based file line. It returns `UUIDv4:line` when the referring document supplies a valid, unique frontmatter `id`. [lore_okf README](</Users/asmith/Documents/ChatGPT/OKF/README.md>)

For the actual skill, set up an audit bundle whose root contains `SKILL.md`, whose eligible typed concepts are the distilled documents, and whose paths preserve the published Markdown links. The audit follows navigation links and checks coverage by concept count. Use its per-concept distances plus the word counts to check the prompt's additional prose coverage target. A graph mount rooted at `docs/refs` can still serve corpus queries. [lore_okf audit documentation](</Users/asmith/Documents/ChatGPT/OKF/README.md:86>)

## Source and acceptance matrix

Use the matrix for source discovery and workflow testing. For each row, prefer the host's docs, the compiler or tool's docs and release notes, and a reproducible example. Record the version and host on each claim. Use broad surveys and tool lists to discover candidates.

| Task | Example search query | Evidence needed |
|---|---|---|
| Call a Go/TinyGo Wasm export from a Worker | `site:tinygo.org WebAssembly JavaScript exports wasm_exec` and `site:developers.cloudflare.com/workers WebAssembly import instantiate` | A pinned build and a Worker smoke test, with imports and required glue accounted for. [TinyGo Wasm](https://tinygo.org/docs/guides/webassembly/) · [Go Wasm](https://go.dev/wiki/WebAssembly) |
| Call a Rust Wasm export from a Worker | `site:rustwasm.github.io wasm-bindgen bundler target ESM` and `site:developers.cloudflare.com/workers wrangler bundling wasm` | A pinned build, working imports, and a check of what Wrangler bundles. [wasm-bindgen guide](https://rustwasm.github.io/docs/wasm-bindgen/) · [Wrangler bundling](https://developers.cloudflare.com/workers/wrangler/bundling/) |
| Build and debug a complete Rust Worker | `site:developers.cloudflare.com/workers rust workers-rs worker-build wrangler dev` | A locally runnable Worker and a reproducible example of diagnosing a build or runtime failure. [Rust Workers](https://developers.cloudflare.com/workers/languages/rust/) |
| Diagnose a binary, import, or host mismatch | `site:doc.rust-lang.org/rustc wasm32-unknown-unknown wasip1 wasip2` and `site:github.com/bytecodealliance/wasm-tools validate print` | A way to inspect and validate the binary, identify its required imports, and compare them with the intended host. [Rust target support](https://doc.rust-lang.org/rustc/platform-support.html) · [wasm-tools](https://github.com/bytecodealliance/wasm-tools) |
| Decide whether optimization is worthwhile | `site:github.com/WebAssembly/binaryen wasm-opt optimization size` and `site:developers.cloudflare.com/workers wasm performance limits` | Correctness before and after optimization, artifact size, cold-start measurements, and throughput on a representative workload. [Binaryen](https://github.com/WebAssembly/binaryen) · [Workers Wasm runtime](https://developers.cloudflare.com/workers/runtime-apis/webassembly/) |

Use the core specification, WASI repository, and Component Model documentation when a search needs to resolve terminology or distinguish formats and interfaces. [WebAssembly Core](https://www.w3.org/TR/wasm-core/) · [WASI](https://github.com/WebAssembly/WASI) · [Component Model](https://component-model.bytecodealliance.org/)

## Appendix. Original seed URLs

The original attachment contains 199 URL mentions. This appendix preserves all 186 distinct URL strings in first-appearance order within each section. Use the source manifest to resolve redirects, canonicalize URLs, and record acquisition outcomes.

### WASM workflow and reference links

- <https://www.webassembly-wasm.com/compilation-pipelines-toolchain-setup/esm-bindings-module-generation/>
- <https://www.webassembly-wasm.com/compilation-pipelines-toolchain-setup/rust-to-wasm-compilation-guide/>
- <https://www.webassembly-wasm.com/compilation-pipelines-toolchain-setup/wasi-target-builds-and-runtimes/>
- <https://www.webassembly-wasm.com/compilation-pipelines-toolchain-setup/cc-to-wasm-with-emscripten/>
- <https://www.webassembly-wasm.com/compilation-pipelines-toolchain-setup/linking-with-wasm-ld/>
- <https://www.webassembly-wasm.com/js-wasm-interop-memory-management/wasm-in-nodejs-deno-and-bun/>
- <https://www.webassembly-wasm.com/compilation-pipelines-toolchain-setup/>
- <https://www.webassembly-wasm.com/production-wasm-workloads-and-deployment/other-languages-in-the-browser/>
- <https://www.webassembly-wasm.com/compilation-pipelines-toolchain-setup/testing-and-verifying-wasm-builds/>
- <https://www.webassembly-wasm.com/compilation-pipelines-toolchain-setup/local-development-server-configurations/>
- <https://www.webassembly-wasm.com/compilation-pipelines-toolchain-setup/cross-platform-build-automation/>
- <https://www.webassembly-wasm.com/compilation-pipelines-toolchain-setup/wasm-optimization-flags-size-reduction/>
- <https://www.webassembly-wasm.com/webassembly-core-concepts-browser-runtime/module-caching-and-startup-performance/>
- <https://www.webassembly-wasm.com/production-wasm-workloads-and-deployment/porting-javascript-hot-paths-to-wasm/>
- <https://www.webassembly-wasm.com/js-wasm-interop-memory-management/>
- <https://www.webassembly-wasm.com/production-wasm-workloads-and-deployment/cryptography-and-untrusted-code/>
- <https://www.webassembly-wasm.com/webassembly-core-concepts-browser-runtime/webassembly-text-format-wat-basics/>
- <https://www.webassembly-wasm.com/webassembly-core-concepts-browser-runtime/polyfill-alternatives-fallbacks/>
- <https://www.webassembly-wasm.com/compilation-pipelines-toolchain-setup/wasm-performance-benchmarking/>
- <https://www.webassembly-wasm.com/webassembly-core-concepts-browser-runtime/debugging-and-profiling-wasm-modules/>
- <https://www.webassembly-wasm.com/js-wasm-interop-memory-management/memory-profiling-and-leak-detection/>
- <https://www.webassembly-wasm.com/production-wasm-workloads-and-deployment/machine-learning-inference-in-the-browser/>
- <https://www.webassembly-wasm.com/production-wasm-workloads-and-deployment/databases-and-persistent-storage/>
- <https://www.webassembly-wasm.com/production-wasm-workloads-and-deployment/media-processing-and-codecs/>
- <https://www.webassembly-wasm.com/production-wasm-workloads-and-deployment/serverless-and-edge-deployment/>
- <https://www.webassembly-wasm.com/production-wasm-workloads-and-deployment/observability-and-error-reporting/>
- <https://www.webassembly-wasm.com/webassembly-core-concepts-browser-runtime/wasm-binary-format-deep-dive/>
- <https://www.webassembly-wasm.com/webassembly-core-concepts-browser-runtime/wasm-instantiation-lifecycle/>
- <https://www.webassembly-wasm.com/production-wasm-workloads-and-deployment/plugin-systems-and-extensibility/>
- <https://www.webassembly-wasm.com/webassembly-core-concepts-browser-runtime/wasm-simd-vectorized-computation/>
- <https://www.webassembly-wasm.com/js-wasm-interop-memory-management/wasm-bindgen-deep-dive/>
- <https://www.webassembly-wasm.com/js-wasm-interop-memory-management/sharedarraybuffer-atomics-threading/>
- <https://www.webassembly-wasm.com/webassembly-core-concepts-browser-runtime/browser-sandbox-security-boundaries/>
- <https://www.webassembly-wasm.com/webassembly-core-concepts-browser-runtime/stack-vs-heap-execution-model/>
- <https://www.webassembly-wasm.com/production-wasm-workloads-and-deployment/full-stack-frameworks-with-wasm/>
- <https://www.webassembly-wasm.com/js-wasm-interop-memory-management/wasm-component-model-and-wit-bindings/>
- <https://www.webassembly-wasm.com/webassembly-core-concepts-browser-runtime/post-mvp-wasm-proposals/>
- <https://www.webassembly-wasm.com/webassembly-core-concepts-browser-runtime/tables-and-dynamic-linking/>
- <https://www.webassembly-wasm.com/webassembly-core-concepts-browser-runtime/engine-tiering-and-jit-compilation/>
- <https://www.webassembly-wasm.com/webassembly-core-concepts-browser-runtime/troubleshooting-common-wasm-errors/>
- <https://www.webassembly-wasm.com/production-wasm-workloads-and-deployment/wasm-in-extensions-and-desktop-apps/>
- <https://www.webassembly-wasm.com/js-wasm-interop-memory-management/zero-copy-data-transfer-patterns/>
- <https://www.webassembly-wasm.com/js-wasm-interop-memory-management/passing-complex-types-across-the-boundary/>
- <https://www.webassembly-wasm.com/js-wasm-interop-memory-management/linear-memory-management-and-allocators/>
- <https://www.webassembly-wasm.com/js-wasm-interop-memory-management/errors-and-traps-across-the-boundary/>
- <https://www.webassembly-wasm.com/js-wasm-interop-memory-management/async-and-event-loop-integration/>

### Skill format and writing

- <https://huggingface.co/learn/context-course/en/unit1/skill-format>
- <https://www.skillsdirectory.com/docs/skill-md-format>
- <https://aiskill.market/blog/claude-code-skill-md-format>
- <https://agentskills.io/specification>
- <https://www.gitbook.com/blog/skill-md#add-guardrails-and-common-pitfalls>

### AGENTS.md format and writing

- <https://www.mdskills.ai/specs/agents-md>
- <https://aaif.io/blog/writing-an-effective-agents-md>
- <https://agents.md/>

### OKF, OpenLore, and QMD

- <https://okf.md/>
- <https://okf.md/spec/>
- <https://okf.md/skill/>
- <https://okf.md/validator/>
- <https://okf.md/tools/>
- <https://okf.md/examples/>
- <https://github.com/tobi/qmd>
- <https://github.com/aakarim/OpenLore>
- <https://openlore.sh/docs/quickstart/>
- <https://openlore.sh/docs/create-knowledge-repository/>
- <https://openlore.sh/docs/codex/>
- <https://openlore.sh/docs/usage/>
- <https://openlore.sh/docs/knowledge-cleanup/>
- <https://openlore.sh/docs/company-brain/>
- <https://openlore.sh/docs/llm-wiki/>
- <https://openlore.sh/docs/coding-style-guide/>
- <https://openlore.sh/docs/commands/>
- <https://openlore.sh/docs/lore-cli/>
- <https://openlore.sh/docs/openlore-yml/>
- <https://openlore.sh/docs/rules-stdlib/>
- <https://openlore.sh/docs/docsets/>
- <https://openlore.sh/docs/writing/>
- <https://openlore.sh/docs/plugins/>
- <https://openlore.sh/docs/folder-rules/>

### Just and maintenance recipes

- <https://just.systems/man/en/>
- <https://just.systems/man/en/sharing-environment-variables-between-recipes.html>
- <https://just.systems/man/en/lists.html>
- <https://just.systems/man/en/conditional-expressions.html>
- <https://just.systems/man/en/command-evaluation-using-backticks.html>
- <https://just.systems/man/en/dependencies.html>
- <https://just.systems/man/en/documentation-comments.html>
- <https://just.systems/man/en/modules.html>
- <https://just.systems/man/en/safer-bash-shebang-recipes.html>
- <https://just.systems/man/en/expressions-and-substitutions.html>
- <https://just.systems/man/en/shebang-recipes.html>
- <https://just.systems/man/en/variables-and-assignments.html>
- <https://just.systems/man/en/setting-variables-in-a-recipe.html>
- <https://just.systems/man/en/user-defined-functions.html>
- <https://just.systems/man/en/multi-line-constructs.html>
- <https://just.systems/man/en/script-recipes.html>
- <https://just.systems/man/en/script-and-shebang-recipe-temporary-files.html>
- <https://just.systems/man/en/sigils.html>
- <https://just.systems/man/en/changing-the-working-directory-in-a-recipe.html>
- <https://just.systems/man/en/imports.html>
- <https://just.systems/man/en/invoking-justfiles-in-other-directories.html>
- <https://just.systems/man/en/fallback-to-parent-justfiles.html>
- <https://just.systems/man/en/attributes.html>
- <https://just.systems/man/en/requiring-confirmation-for-recipes.html>
- <https://just.systems/man/en/markdown-justfiles.html>
- <https://just.systems/man/en/setting-variables-from-the-command-line.html>
- <https://just.systems/man/en/settings.html>
- <https://just.systems/man/en/functions.html>
- <https://just.systems/man/en/just-scripts.html>
- <https://just.systems/man/en/constants.html>
- <https://just.systems/man/en/nodejs-packagejson-script-compatibility.html>
- <https://just.systems/man/en/skill-for-agents.html>
- <https://just.systems/man/en/python-recipes-with-uv.html>
- <https://just.systems/man/en/activating-environments.html>
- <https://just.systems/man/en/adding-and-removing-environment-variables.html>

### Additional WASM content

- <https://web.dev/articles/webassembly-performance-patterns-for-web-apps>
- <https://cosmonic.com/blog/forrester-best-practices-for-wasm>
- <https://www.coddykit.com/blog/mastering-webassembly-best-practices-for-high-performance-apps-post-2-5-512448>
- <https://kanopylabs.com/blog/webassembly-wasm-for-web-apps>
- <https://notes.kodekloud.com/docs/Exploring-WebAssembly-WASM/Compiling-to-WebAssembly/Best-Practices-for-Writing-Secure-WASM-Code/page>
- <https://developers.cloudflare.com/workers/best-practices/>
- <https://developers.cloudflare.com/workers/runtime-apis/webassembly/>
- <https://developers.cloudflare.com/workers/runtime-apis/webassembly/javascript/>
- <https://blog.cloudflare.com/webassembly-on-cloudflare-workers>
- <https://medium.com/@sonal.sadafal/the-power-of-wasm-in-cloudflare-workers-fast-secure-and-10m-requests-sec-59be76909d66>
- <https://webassembly.org/docs/security/>
- <https://www.daemoncore.app/blog/webassembly-security-boundaries-memory-isolation-and-sandbox-escapes>
- <https://nickb.dev/blog/reality-check-for-cloudflare-wasm-workers-and-rust/>
- <https://www.pilecode.com/en/blog/webassembly-performance-optimization-complete-guide>
- <https://github.com/vshymanskyy/awesome-wasm-tools>
- <https://github.com/WebAssembly/tool-conventions>
- <https://wasm-chart.pengowray.com/>
- <https://webassembly.org/features/>
- <https://kripken.github.io/blog/binaryen/2019/06/11/fuzz-reduce-productivity.html>
- <https://github.com/nebulet/nebulet>
- <https://www.infoworld.com/article/2257177/meet-wasmjit-your-future-embeddable-webassembly-runtime.html>
- <https://www.wasmjit.org/blog/spectre-mitigations-part-1.html>
- <https://github.com/rianhunter/wasmjit>
- <https://github.com/WAVM/WAVM>
- <https://wasmer.io/>
- <https://github.com/wasm3/wasm3>
- <https://github.com/WebAssembly/wabt>
- <https://rustwasm.github.io/book/introduction.html>
- <https://rustwasm.github.io/book/reference/js-ffi.html>
- <https://rustwasm.github.io/book/reference/time-profiling.html>
- <https://rustwasm.github.io/book/reference/debugging.html>
- <https://rustwasm.github.io/book/reference/project-templates.html>
- <https://rustwasm.github.io/book/reference/crates.html>
- <https://rustwasm.github.io/book/reference/tools.html>
- <https://rustwasm.github.io/book/reference/code-size.html>
- <https://webassembly.org/getting-started/advanced-tools/>
- <https://notes.kodekloud.com/docs/Exploring-WebAssembly-WASM/WebAssembly-Core-Concepts/WASM-Tools-and-Ecosystem/page>
- <https://notes.kodekloud.com/docs/Exploring-WebAssembly-WASM/WebAssembly-Core-Concepts/Memory-and-Tables/page>
- <https://notes.kodekloud.com/docs/Exploring-WebAssembly-WASM/WebAssembly-Core-Concepts/Instructions-and-Data-Types/page>
- <https://notes.kodekloud.com/docs/Exploring-WebAssembly-WASM/WebAssembly-Core-Concepts/WebAssembly-Modules/page>
- <https://notes.kodekloud.com/docs/Exploring-WebAssembly-WASM/WebAssembly-Core-Concepts/WebAssembly-Architecture/page>
- <https://notes.kodekloud.com/docs/Exploring-WebAssembly-WASM/WebAssembly-Core-Concepts/Section-Summary/page>
- <https://notes.kodekloud.com/docs/Exploring-WebAssembly-WASM/Introduction-to-WebAssembly-WASM/WebAssembly-vs-JavaScript/page>
- <https://notes.kodekloud.com/docs/Exploring-WebAssembly-WASM/Getting-Started-with-WebAssembly/Understanding-the-WebAssembly-Binary-Format/page>
- <https://notes.kodekloud.com/docs/Exploring-WebAssembly-WASM/Getting-Started-with-WebAssembly/Understanding-the-WebAssembly-Text-Format-WAT/page>
- <https://notes.kodekloud.com/docs/Exploring-WebAssembly-WASM/Getting-Started-with-WebAssembly/WebAssembly-System-InterfaceWASI/page>
- <https://notes.kodekloud.com/docs/Exploring-WebAssembly-WASM/Getting-Started-with-WebAssembly/Creating-a-simple-WebAssembly-Module/page>
- <https://notes.kodekloud.com/docs/Exploring-WebAssembly-WASM/Getting-Started-with-WebAssembly/WebAssembly-JavaScript-API/page>
- <https://notes.kodekloud.com/docs/Exploring-WebAssembly-WASM/Getting-Started-with-WebAssembly/Running-WebAssembly-in-the-Browser/page>
- <https://notes.kodekloud.com/docs/Exploring-WebAssembly-WASM/Compiling-to-WebAssembly/WASM-Compilers/page>
- <https://notes.kodekloud.com/docs/Exploring-WebAssembly-WASM/Compiling-to-WebAssembly/Emscripten-Compiler/page>
- <https://notes.kodekloud.com/docs/Exploring-WebAssembly-WASM/Compiling-to-WebAssembly/Demo-Compiling-from-WAT-to-WASM/page>
- <https://notes.kodekloud.com/docs/Exploring-WebAssembly-WASM/Compiling-to-WebAssembly/Demo-Compiling-Rust-to-WASM-using-wasm-pack/page>
- <https://notes.kodekloud.com/docs/Exploring-WebAssembly-WASM/Compiling-to-WebAssembly/Optimizing-Compiled-WASM-code/page>
- <https://notes.kodekloud.com/docs/Exploring-WebAssembly-WASM/Compiling-to-WebAssembly/Demo-Debugging-WebAssembly/page>
- <https://notes.kodekloud.com/docs/Exploring-WebAssembly-WASM/Future-WebAssembly-in-Cloud/WASM-Beyond-the-Browser/page>
- <https://notes.kodekloud.com/docs/Exploring-WebAssembly-WASM/Future-WebAssembly-in-Cloud/WASM-Runtimes/page>
- <https://notes.kodekloud.com/docs/Exploring-WebAssembly-WASM/Future-WebAssembly-in-Cloud/Introduction-to-Cloud-Native-WASM/page>
- <https://notes.kodekloud.com/docs/Exploring-WebAssembly-WASM/Future-WebAssembly-in-Cloud/Demo-WASM-in-Serverside-with-NodeJS/page>
- <https://notes.kodekloud.com/docs/Exploring-WebAssembly-WASM/Future-WebAssembly-in-Cloud/Exploring-WebAssembly-WASM-and-Docker/page>
- <https://notes.kodekloud.com/docs/Exploring-WebAssembly-WASM/Future-WebAssembly-in-Cloud/Demo-WASM-and-Docker-Integration/page>
- <https://notes.kodekloud.com/docs/Exploring-WebAssembly-WASM/Future-WebAssembly-in-Cloud/WASM-Tools-and-Frameworks-WasmCloud-Fermyon-Spin-framework/page>
- <https://notes.kodekloud.com/docs/Exploring-WebAssembly-WASM/Community-Resources/Community-and-Resources/page>
- <https://github.com/WebAssembly>
- <https://github.com/wasm-tool/awesome-wasm>
- <https://developer.mozilla.org/en-US/docs/WebAssembly>
- <https://webassembly.org/>
- <https://spin.fermyon.dev/>
- <https://wasmcloud.com/>
- <https://wasmcon.org/>
- <https://kodekloud.com/pages/community/>
- <https://github.com/alexcrichton/wasm-gc>
- <https://github.com/bytecodealliance/lucet>
