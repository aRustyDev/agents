// A local Unix socket feeds requests to one authenticated, deployed Worker service binding.
const http = require("node:http");
const { getPlatformProxy } = require(process.argv[2]);
const [configPath, socketPath, workerName] = process.argv.slice(3);

async function main() {
  const proxy = await getPlatformProxy({ configPath, remoteBindings: true, persist: false, envFiles: [] });
  const server = http.createServer(async (input, output) => {
    try {
      const body = [];
      for await (const chunk of input) body.push(chunk);
      const headers = {};
      for (const key of ["content-type", "x-request-id"]) {
        if (input.headers[key]) headers[key] = input.headers[key];
      }
      const result = await proxy.env.STAGING.fetch("https://" + workerName + ".internal" + input.url, {
        method: input.method, headers, body: body.length ? Buffer.concat(body) : undefined, redirect: "manual"
      });
      output.writeHead(result.status);
      output.end(Buffer.from(await result.arrayBuffer()));
    } catch {
      output.writeHead(502);
      output.end("staging service binding failed");
    }
  });
  server.listen(socketPath);
  process.once("SIGTERM", () => server.close(async () => {
    await proxy.dispose();
    process.exit(0);
  }));
}
main().catch(error => { console.error(error.message); process.exitCode = 1; });
