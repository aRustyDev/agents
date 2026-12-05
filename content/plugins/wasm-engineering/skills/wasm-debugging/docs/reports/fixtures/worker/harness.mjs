import { readFileSync } from "node:fs";

const bytes = readFileSync(process.argv[2] ?? "unit.wasm");
const module = new WebAssembly.Module(bytes);
const instance = new WebAssembly.Instance(module, {
  fixture: { increment: (value) => value + 1 },
});
console.log(instance.exports.answer());
