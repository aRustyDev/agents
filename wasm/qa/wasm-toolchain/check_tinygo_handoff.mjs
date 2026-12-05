import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { resolve } from "node:path";

const [guestPath, shimPath, smallPath, largePath] = process.argv.slice(2).map((path) => resolve(path));
const hash = (bytes) => createHash("sha256").update(bytes).digest("hex");
const guest = readFileSync(guestPath);
assert.equal(hash(guest), "b13bb0def29ae6b8be16c113ff5bc338237d0bf626413ac35b9e2ce8367d7f58");
assert.equal(hash(readFileSync(shimPath)), "83ff131e74f563ea235f433153f213c23de42b7a80af01142411cb163a7ffb45");
createRequire(import.meta.url)(shimPath);

const module = await WebAssembly.compile(guest);
const tests = [
  ["small", readFileSync(smallPath), 4, "040355cb1ae23a811ca5f955e4dffd0c1c8b74c81da243bb45667c2f9376023f"],
  ["large", readFileSync(largePath), 1025, "78751e8eb200089e3e3e17524df3f48d2799a01aa18b2d63b148b3c8c6fe4cba"],
  ["empty", Buffer.alloc(0), 0],
  ["prefix-control", Buffer.from("WARN\nWARN x\nWARNX \n WARN z\nWARN 東\nWARN last"), 3],
];

const results = [];
for (const [name, bytes, expected, expectedHash] of tests) {
  if (expectedHash) assert.equal(hash(bytes), expectedHash);
  const go = new globalThis.Go();
  const instance = await WebAssembly.instantiate(module, go.importObject);
  const { _initialize, count_warn_lines, input_pointer, memory } = instance.exports;
  assert.equal(typeof _initialize, "function");
  await go.run(instance);
  new Uint8Array(memory.buffer, input_pointer(), bytes.length).set(bytes);
  const matches = count_warn_lines(bytes.length);
  assert.equal(matches, expected);
  results.push({ name, bytes: bytes.length, sha256: hash(bytes), matches });
}
console.log(JSON.stringify({
  node: process.version,
  platform: process.platform,
  architecture: process.arch,
  target: "wasm, TinyGo core reactor",
  initialization: "fresh instance and release-matched shim per payload",
  guestSha256: hash(guest),
  shimSha256: hash(readFileSync(shimPath)),
  imports: WebAssembly.Module.imports(module),
  exports: WebAssembly.Module.exports(module),
  results,
}, null, 2));
