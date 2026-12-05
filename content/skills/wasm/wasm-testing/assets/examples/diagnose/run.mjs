import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { WASI } from "node:wasi";

const wasmTools = process.env.WASM_TOOLS || "wasm-tools";
const fixtureDir = fileURLToPath(new URL(".", import.meta.url));
const scratch = mkdtempSync(join(tmpdir(), "wasm-diagnose-"));

function runTool(args, expectedStatus = 0) {
  const result = spawnSync(wasmTools, args, { encoding: "utf8", timeout: 15000 });
  if (result.error) throw new Error(`Could not run ${wasmTools}: ${result.error.message}`);
  assert.equal(result.status, expectedStatus, `${args[0]}: ${result.stderr.trim()}`);
  return result;
}

function buildAndInspect(name) {
  const binary = join(scratch, `${name}.wasm`);
  runTool(["parse", join(fixtureDir, `${name}.wat`), "-o", binary]);
  const validation = runTool(["validate", binary]);
  const printed = runTool(["print", binary]).stdout.trim();
  const bytes = readFileSync(binary);
  const module = new WebAssembly.Module(bytes);
  return {
    module,
    evidence: {
      source: `${name}.wat`,
      bytes: bytes.length,
      sha256: createHash("sha256").update(bytes).digest("hex"),
      validation_exit: validation.status,
      imports: WebAssembly.Module.imports(module),
      exports: WebAssembly.Module.exports(module),
      wat: printed,
    },
  };
}

function expectLinkError(module, imports, moduleName, importName) {
  let observed;
  assert.throws(() => new WebAssembly.Instance(module, imports), (error) => {
    observed = { name: error.name, message: error.message };
    return error instanceof WebAssembly.LinkError
      && error.message.includes(moduleName) && error.message.includes(importName);
  });
  return observed;
}

try {
  const toolVersion = runTool(["--version"]).stdout.trim();
  assert.match(toolVersion, /^wasm-tools 1\.264\.0\b/, "Use wasm-tools 1.264.0 for this fixture");

  const core = buildAndInspect("core");
  const missingImport = expectLinkError(core.module, { fixture: {} }, "fixture", "increment");
  const corrected = new WebAssembly.Instance(core.module, { fixture: { increment: (n) => n + 1 } });
  const answer = corrected.exports.answer();
  assert.equal(answer, 42);

  const preview1 = buildAndInspect("wasi-preview1");
  const missingWasi = expectLinkError(preview1.module, { wasi_snapshot_preview1: {} },
    "wasi_snapshot_preview1", "sched_yield");
  const wasi = new WASI({ version: "preview1", returnOnExit: true });
  const wasiExit = wasi.start(new WebAssembly.Instance(preview1.module, wasi.getImportObject()));
  assert.equal(wasiExit, 0);

  // Core Wasm header and a type-section length of one byte with its payload missing.
  const truncated = Buffer.from([0x00, 0x61, 0x73, 0x6d, 0x01, 0x00, 0x00, 0x00, 0x01, 0x01]);
  const invalid = join(scratch, "truncated.wasm");
  writeFileSync(invalid, truncated);
  const diagnostic = runTool(["validate", invalid], 1);
  assert.match(diagnostic.stderr, /error: unexpected end-of-file \(at offset 0xa\)/);
  assert.throws(() => new WebAssembly.Module(truncated), WebAssembly.CompileError);

  console.log(JSON.stringify({
    schema_version: 1,
    recorded_at: new Date().toISOString(),
    host: { runtime: "Node.js", version: process.version, platform: process.platform, architecture: process.arch },
    wasm_tools: toolVersion,
    target: "Handwritten WAT compiled to core Wasm",
    core: { ...core.evidence, missing_import: missingImport, corrected_result: answer },
    wasi_preview1: { ...preview1.evidence, missing_import: missingWasi, node_wasi_exit: wasiExit },
    invalid_binary: {
      bytes: truncated.toString("hex"),
      validation_exit: diagnostic.status,
      diagnostic: diagnostic.stderr.trim(),
      node_error: "CompileError",
    },
  }, null, 2));
} finally {
  rmSync(scratch, { recursive: true, force: true });
}
