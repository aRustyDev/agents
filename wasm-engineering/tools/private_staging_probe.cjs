// A local Unix socket feeds requests to one authenticated, deployed Worker service binding.
const fs = require("node:fs");
const http = require("node:http");

function forward(binding, workerName, recordTiming) {
  return async (input, output) => {
    const timed = recordTiming && input.method === "POST" && input.url.startsWith("/scan/round-");
    const entered = timed && process.hrtime.bigint();
    try {
      const body = [];
      for await (const chunk of input) body.push(chunk);
      const headers = {};
      for (const key of ["content-type", "x-request-id"]) {
        if (input.headers[key]) headers[key] = input.headers[key];
      }
      const url = "https://" + workerName + ".internal" + input.url;
      const init = {
        method: input.method, headers, body: body.length ? Buffer.concat(body) : undefined, redirect: "manual"
      };
      const dispatched = timed && process.hrtime.bigint();
      const result = await binding.fetch(url, init);
      const receivedHeaders = timed && process.hrtime.bigint();
      output.writeHead(result.status);
      const bytes = Buffer.from(await result.arrayBuffer());
      const buffered = timed && process.hrtime.bigint();
      output.end(bytes);
      if (timed) {
        recordTiming({
          trial: input.url.slice("/scan/".length), mode: headers["x-request-id"],
          status: result.status, response_bytes: bytes.length,
          prepare_ns: Number(dispatched - entered), fetch_headers_ns: Number(receivedHeaders - dispatched),
          drain_ns: Number(buffered - receivedHeaders), upstream_ns: Number(buffered - dispatched),
          total_ns: Number(buffered - entered)
        });
      }
    } catch (error) {
      if (output.headersSent) { output.destroy(error); return; }
      output.writeHead(502);
      output.end("staging service binding failed");
    }
  };
}

async function main() {
  const { getPlatformProxy } = require(process.argv[2]);
  const [configPath, socketPath, workerName] = process.argv.slice(3);
  const proxy = await getPlatformProxy({ configPath, remoteBindings: true, persist: false, envFiles: [] });
  const filename = process.env.WASM_WARM_PROXY_LOG;
  const recordTiming = filename && (row => fs.appendFileSync(filename, JSON.stringify(row) + "\n"));
  const server = http.createServer(forward(proxy.env.STAGING, workerName, recordTiming));
  server.listen(socketPath);
  process.once("SIGTERM", () => server.close(async () => {
    await proxy.dispose();
    process.exit(0);
  }));
}
module.exports = { forward };
if (require.main === module) main().catch(error => { console.error(error.message); process.exitCode = 1; });
