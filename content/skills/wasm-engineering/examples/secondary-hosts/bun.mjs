import assert from 'node:assert/strict';
import { isAbsolute } from 'node:path';
import { pathToFileURL } from 'node:url';
import asset from './core.wasm';

assert.equal(typeof asset, 'string');
const absolute = isAbsolute(asset);
const url = absolute ? pathToFileURL(asset) : new URL(asset, import.meta.url);
const {instance} = await WebAssembly.instantiate(await Bun.file(url).arrayBuffer(), {
  fixture: {increment: value => value + 1}
});
const answer = instance.exports.answer();
assert.equal(answer, 42);
console.log(JSON.stringify({ asset: asset.split('/').pop(), absolute, answer }));
