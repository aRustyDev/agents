import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { chromium } from 'playwright-core';

const [browserPath, corePath, sharedPath] = process.argv.slice(2);
const [core, shared] = await Promise.all([readFile(corePath), readFile(sharedPath)]);
const pageSource = `<!doctype html><meta charset="utf-8"><script type="module">
  const isolated = globalThis.crossOriginIsolated;
  try {
    const response = await fetch(isolated ? '/shared.wasm' : '/core.wasm');
    const mime = response.headers.get('content-type');
    const {instance} = await WebAssembly.instantiateStreaming(response, {
      fixture: {increment: value => value + 1}
    });
    window.result = {
      isolated, mime, answer: instance.exports.answer(),
      sharedMemory: typeof SharedArrayBuffer === 'function' &&
        instance.exports.memory?.buffer instanceof SharedArrayBuffer
    };
  } catch (error) {
    window.result = {error: String(error)};
  }
</script>`;

const server = createServer((request, response) => {
  switch (request.url) {
    case '/isolated':
      response.setHeader('Cross-Origin-Opener-Policy', 'same-origin');
      response.setHeader('Cross-Origin-Embedder-Policy', 'require-corp');
      // Both routes serve the same host code.
    case '/fallback':
      response.writeHead(200, {'Content-Type': 'text/html'});
      response.end(pageSource);
      break;
    case '/core.wasm':
    case '/shared.wasm':
      response.writeHead(200, {'Content-Type': 'application/wasm'});
      response.end(request.url === '/shared.wasm' ? shared : core);
      break;
    default:
      response.writeHead(404).end();
  }
});

await new Promise((resolve, reject) => {
  server.once('error', reject);
  server.listen(0, '127.0.0.1', resolve);
});
let browser;
try {
  browser = await chromium.launch({ executablePath: browserPath });
  const origin = `http://127.0.0.1:${server.address().port}`;
  const routes = {};
  for (const [route, isolated] of [['isolated', true], ['fallback', false]]) {
    const page = await browser.newPage();
    try {
      await page.goto(`${origin}/${route}`);
      await page.waitForFunction(() => window.result !== undefined);
      const actual = await page.evaluate(() => window.result);
      assert.deepEqual(actual, {
        isolated, mime: 'application/wasm', answer: 42, sharedMemory: isolated
      });
      routes[route] = actual;
    } finally {
      await page.close();
    }
  }
  console.log(JSON.stringify({ browser: browser.version(), routes }));
} finally {
  try {
    await browser?.close();
  } finally {
    await new Promise((resolve, reject) => server.close(error => error ? reject(error) : resolve()));
  }
}
