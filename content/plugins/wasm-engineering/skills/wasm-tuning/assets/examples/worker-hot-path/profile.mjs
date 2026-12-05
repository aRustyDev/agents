import assert from "node:assert/strict";
import { readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";

const WebSocket = createRequire(new URL("../benchmark/package.json", import.meta.url))("ws");

const [inspectorPort, workerPort, payloadPath, expectedMatches, output] = process.argv.slice(2);
const targetResponse = await fetch(`http://127.0.0.1:${inspectorPort}/json/list`);
assert.equal(targetResponse.status, 200);
const targets = (await targetResponse.json()).filter((target) => target.webSocketDebuggerUrl);
assert.equal(targets.length, 1, "expected one local Worker inspector target");
const url = new URL(targets[0].webSocketDebuggerUrl);
assert.equal(url.protocol, "ws:");
assert.equal(url.hostname, "127.0.0.1");
assert.equal(url.port, inspectorPort);

const socket = new WebSocket(url, { origin: `http://${url.host}` });
const pending = new Map();
let lastId = 0;
socket.addEventListener("message", ({ data }) => {
  const message = JSON.parse(data);
  const operation = pending.get(message.id);
  if (!operation) return;
  pending.delete(message.id);
  clearTimeout(operation.timeout);
  if (message.error) operation.reject(new Error(JSON.stringify(message.error)));
  else operation.resolve(message.result);
});
await new Promise((resolve, reject) => {
  const timeout = setTimeout(() => reject(new Error("inspector connection timed out")), 5000);
  socket.addEventListener("open", () => { clearTimeout(timeout); resolve(); }, { once: true });
  socket.addEventListener("error", (event) => {
    clearTimeout(timeout);
    reject(event.error ?? new Error(event.message || "could not connect to local inspector"));
  }, { once: true });
});

function command(method, params = {}) {
  return new Promise((resolve, reject) => {
    const id = ++lastId;
    const timeout = setTimeout(() => {
      pending.delete(id);
      reject(new Error(`${method} timed out`));
    }, 5000);
    pending.set(id, { resolve, reject, timeout });
    socket.send(JSON.stringify({ id, method, params }));
  });
}

const body = readFileSync(payloadPath);
try {
  await command("Profiler.enable");
  await command("Profiler.setSamplingInterval", { interval: 200 });
  await command("Profiler.start");
  for (let i = 0; i < 140; i++) {
    const response = await fetch(`http://127.0.0.1:${workerPort}/`, { method: "POST", body });
    assert.equal(response.status, 200);
    assert.deepEqual(await response.json(), { matches: Number(expectedMatches), bytes: body.length });
  }
  const { profile } = await command("Profiler.stop");
  writeFileSync(output, JSON.stringify(profile));
  const hits = profile.nodes
    .filter(({ callFrame }) => callFrame.functionName === "countMatchingLines")
    .reduce((total, node) => total + (node.hitCount ?? 0), 0);
  assert.ok(hits > 0, "profile did not sample countMatchingLines");
  console.log(JSON.stringify({ sampled_function: "countMatchingLines", function_samples: hits,
    total_samples: profile.samples.length, requests: 140, sampling_interval_microseconds: 200 }));
} finally {
  socket.terminate();
}
