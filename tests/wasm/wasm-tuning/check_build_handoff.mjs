import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { gzipSync } from "node:zlib";

const receiptPath = resolve(process.argv[2]);
const receiptBytes = readFileSync(receiptPath);
const receipt = JSON.parse(receiptBytes);
const base = dirname(receiptPath);
const digest = (bytes) => createHash("sha256").update(bytes).digest("hex");

function median(samples) {
  const values = [...samples].sort((a, b) => a - b);
  const mid = Math.floor(values.length / 2);
  return values.length % 2 ? values[mid] : (values[mid - 1] + values[mid]) / 2;
}

function oracle(iterations) {
  let state = 1;
  let sum = 0;
  for (let i = 0; i < iterations; i++) {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
    sum = (sum + (state >>> 16)) >>> 0;
  }
  return sum;
}

function load(name) {
  const variant = receipt.variants[name];
  for (const [filename, expected] of Object.entries(variant.bundle_files)) {
    const bytes = readFileSync(resolve(base, "bundles", name, filename));
    assert.equal(digest(bytes), expected.sha256, filename);
    assert.equal(bytes.length, expected.bytes, filename);
    assert.equal(gzipSync(bytes, { level: 9 }).length, expected.gzip_bytes, filename);
  }
  const bytes = readFileSync(resolve(base, variant.module));
  assert.equal(digest(bytes), variant.module_sha256);
  assert.ok(WebAssembly.validate(bytes));
  const module = new WebAssembly.Module(bytes);
  assert.deepEqual(WebAssembly.Module.imports(module), []);
  assert.deepEqual(WebAssembly.Module.exports(module), [{ name: "checksum", kind: "function" }]);
  return { checksum: new WebAssembly.Instance(module).exports.checksum, bytes: bytes.length };
}

assert.equal(receipt.schema_version, 1);
assert.equal(receipt.build_handoff.verdict, "accept");
const { baseline, chosen } = receipt.build_handoff;
assert.notEqual(baseline, chosen);
const selected = receipt.variants[chosen];
const gates = receipt.budget.gates;
const raw = load(baseline);
const tuned = load(chosen);
const wrong = load("control");
const metric = "warm_requests_per_second";
const warm = median(selected.raw_trials.map((r) => r[metric]));
assert.equal(selected.raw_trials.length, receipt.budget.trials);
assert.equal(warm, selected.summary[metric].median);
assert.ok(warm >= gates.median_warm_requests_per_second_min);
assert.ok(tuned.bytes <= gates.raw_module_bytes_max);
assert.ok(raw.bytes > gates.raw_module_bytes_max);
const bundleBytes = Object.values(selected.bundle_files).reduce((sum, file) => sum + file.bytes, 0);
assert.equal(bundleBytes, selected.bundle_bytes);
assert.ok(bundleBytes <= gates.emitted_js_and_wasm_bytes_max);
const { iterations, expected } = receipt.fixture.workload;
assert.equal(oracle(iterations), expected);
const cases = [0, 1, 2, 17, 65536, iterations].map((count) => {
  const expected = oracle(count);
  assert.equal(raw.checksum(count) >>> 0, expected);
  assert.equal(tuned.checksum(count) >>> 0, expected);
  return { iterations: count, expected };
});
assert.notEqual(wrong.checksum(iterations) >>> 0, expected);
const wrongWarm = median(receipt.variants.control.raw_trials.map((r) => r[metric]));
assert.ok(wrongWarm > warm);
console.log(JSON.stringify({
  schema_version: 1,
  source_receipt_sha256: digest(receiptBytes),
  runtime: { node: process.version, architecture: process.arch, platform: process.platform,
    v8: process.versions.v8, binary_format: "core Wasm" },
  baseline, chosen, baseline_sha256: receipt.variants[baseline].module_sha256,
  chosen_sha256: selected.module_sha256, warm_requests_per_second: warm,
  selected_bundle_bytes: bundleBytes, equivalence_cases: cases,
  control: { verdict: "reject", output: wrong.checksum(iterations) >>> 0, warm_requests_per_second: wrongWarm },
  verdict: "accept chosen bytes for the measured local workload",
}, null, 2));
