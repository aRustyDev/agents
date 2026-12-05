import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { deepStrictEqual } from "node:assert/strict";

const [inventoryPath, key, artifactPath, expectedDigest] = process.argv.slice(2);
const inventory = JSON.parse(await readFile(inventoryPath, "utf8"));
if (inventory.schema_version !== 1) throw new Error("Unsupported artifact inventory");
const record = inventory.artifacts[key];
const incoming = await readFile(artifactPath);
const actualDigest = createHash("sha256").update(incoming).digest("hex");
if (actualDigest !== expectedDigest || record.sha256 !== actualDigest) {
  throw new Error("Artifact digest mismatch");
}
if (record.format !== "core-module" || record.validation_exit !== 0) {
  throw new Error("Expected a validated core module");
}

const module = await WebAssembly.compile(incoming);
const imports = WebAssembly.Module.imports(module);
const exports = WebAssembly.Module.exports(module);
const required = inventory.contract.export;
if (!exports.some(({ name, kind }) => name === required.name && kind === required.kind)) {
  throw new Error(`Required function export ${required.name} is missing`);
}
deepStrictEqual(imports, inventory.contract.imports);
deepStrictEqual(exports, [{ name: required.name, kind: required.kind }]);
const payload = WebAssembly.Module.customSections(module, inventory.contract.custom.name);
deepStrictEqual(payload.map((bytes) => Buffer.from(bytes).toString()), [
  inventory.contract.custom.payload,
]);
const instance = await WebAssembly.instantiate(module, {});
const result = instance.exports[required.name](inventory.contract.input);
deepStrictEqual(result, inventory.contract.output);
console.log(JSON.stringify({ sha256: actualDigest, imports, exports, input: inventory.contract.input, result }));
