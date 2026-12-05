// Exercise the actual forwarding callback against a local matched workerd module.
const assert = require("node:assert/strict");
const http = require("node:http");
const { once } = require("node:events");
const { setTimeout: delay } = require("node:timers/promises");
const { forward } = require("../../../../../../../../packages/tools/wasm/private_staging_probe.cjs");

async function main() {
  const [base, hex] = process.argv.slice(2);
  const body = Buffer.from(hex, "hex");
  assert.equal(body.length, 533);
  const marks = [];
  const binding = {
    async fetch(url, init) {
      await delay(35);
      const response = await fetch(base + new URL(url).pathname, init);
      return {
        status: response.status,
        async arrayBuffer() { await delay(25); return response.arrayBuffer(); }
      };
    }
  };
  const server = http.createServer(forward(binding, "local", row => marks.push(row)));
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  try {
    for (const [i, mode] of ["scan", "skip"].entries()) {
      const trial = "round-1-js-warm-small-" + (10000 + i);
      const response = await fetch("http://127.0.0.1:" + server.address().port + "/scan/" + trial,
        { method: "POST", headers: { "x-request-id": mode }, body });
      const bytes = await response.arrayBuffer();
      const result = JSON.parse(Buffer.from(bytes).toString());
      assert.equal(result.mode, mode);
      assert.equal(result.matches, 4);
      assert.equal(result.bytes, 533);
      const mark = marks[i];
      assert.equal(mark.trial, trial);
      assert.equal(mark.mode, mode);
      assert.equal(mark.response_bytes, bytes.byteLength);
      assert.equal(mark.total_ns, mark.prepare_ns + mark.upstream_ns);
      assert.equal(mark.upstream_ns, mark.fetch_headers_ns + mark.drain_ns);
      assert.ok(mark.fetch_headers_ns >= 30e6 && mark.drain_ns >= 20e6, "delay assigned to wrong interval");
    }
    console.log(JSON.stringify(marks));
  } finally { server.closeAllConnections(); server.close(); }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
