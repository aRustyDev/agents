import assert from 'node:assert/strict';
import { pathToFileURL } from 'node:url';

const {answer} = await import(pathToFileURL(process.argv[2]));
assert.equal(answer(20), 42);
console.log(JSON.stringify({ answer: 42 }));
