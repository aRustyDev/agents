// Send a bounded batch through the private staging service binding.
const fs = require("node:fs");

async function main() {
  const [wrangler, configPath, worker] = process.argv.slice(2);
  const { getPlatformProxy } = require(wrangler);
  const requests = JSON.parse(fs.readFileSync(0, "utf8"));
  const proxy = await getPlatformProxy({ configPath, remoteBindings: true, persist: false, envFiles: [] });
  try {
    for (const request of requests) {
      const url = new URL(request.path, "https://" + worker + ".internal");
      url.searchParams.set("mixed_trial", request.trial);
      const headers = { "x-request-id": request.trial };
      if (request.override) {
        headers["Cloudflare-Workers-Version-Overrides"] = worker + '="' + request.override + '"';
      }
      const init = { method: request.method, headers, redirect: "manual" };
      if (request.body) {
        headers["Content-Type"] = "application/json";
        init.body = JSON.stringify(request.body);
      }
      const result = await proxy.env.STAGING.fetch(url.href, init);
      const text = await result.text();
      let body = text;
      try { body = JSON.parse(text); } catch { /* Some fixture errors are plain text. */ }
      console.log("MIXED_RESULT " + JSON.stringify({ trial: request.trial, status: result.status, body }));
    }
  } finally {
    await proxy.dispose();
  }
}
main().catch(error => { console.error(error.message); process.exitCode = 1; });
