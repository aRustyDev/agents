var __defProp = Object.defineProperty;
var __name = (target, value) => __defProp(target, "name", { value, configurable: true });

// ../../../examples/worker-abi/boundary.ts
async function readBoundedBody(request, limit) {
  const declared = Number(request.headers.get("content-length"));
  if (declared > limit) return null;
  if (!request.body) return new Uint8Array();
  const reader = request.body.getReader();
  const chunks = [];
  let size = 0;
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > limit) {
        await reader.cancel().catch(() => {
        });
        return null;
      }
      chunks.push(value);
    }
  } finally {
    reader.releaseLock();
  }
  if (chunks.length === 1) return chunks[0];
  const bytes = new Uint8Array(size);
  let offset = 0;
  for (const chunk of chunks) {
    bytes.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return bytes;
}
__name(readBoundedBody, "readBoundedBody");

// ../../../examples/worker-hot-path/benchmark-worker.ts
var inputLimit = 256 * 1024;
function benchmarkWorker(count) {
  return {
    async fetch(request) {
      if (new URL(request.url).pathname === "/health") return new Response("ready");
      if (request.method !== "POST") return new Response(null, { status: 405 });
      const bytes = await readBoundedBody(request, inputLimit);
      if (bytes === null) return new Response(null, { status: 413 });
      return Response.json({ matches: count(bytes), bytes: bytes.length });
    }
  };
}
__name(benchmarkWorker, "benchmarkWorker");

// ../../../examples/worker-hot-path/hosted/entry.ts
function benchmark(variant, scan) {
  let isolate;
  let ordinal = 0;
  return {
    async fetch(request, env) {
      const path = new URL(request.url).pathname;
      if (path === "/health") return new Response("ready");
      const version = env.VERSION.id;
      if (path === "/which") return Response.json({ variant, version });
      if (!(path === "/scan" || path.startsWith("/scan/")) || request.method !== "POST") return new Response(null, { status: 404 });
      const bytes = await readBoundedBody(request, inputLimit);
      if (!bytes) return new Response(null, { status: 413 });
      isolate ??= crypto.randomUUID();
      const invocation = ++ordinal;
      const matches = await scan(bytes);
      const trial = path.substring("/scan/".length);
      if (/^round-[1-4]-(js|rust|go|tinygo)-(first|warmup|warm)-(small|large)-[0-9]+$/.test(trial)) {
        console.log("benchmark trial " + trial);
      }
      return Response.json({
        variant,
        version,
        isolate,
        ordinal: invocation,
        colo: request.cf?.colo,
        bytes: bytes.length,
        matches
      });
    }
  };
}
__name(benchmark, "benchmark");

// ../../../examples/worker-hot-path/worker-js.ts
function countMatchingLines(bytes) {
  let matches = 0;
  let start = 0;
  while (start < bytes.length) {
    if (bytes[start] === 87 && bytes[start + 1] === 65 && bytes[start + 2] === 82 && bytes[start + 3] === 78 && bytes[start + 4] === 32) {
      matches++;
    }
    while (start < bytes.length && bytes[start] !== 10) start++;
    start++;
  }
  return matches;
}
__name(countMatchingLines, "countMatchingLines");
var worker_js_default = benchmarkWorker(countMatchingLines);

// entry.ts
var entry_default = benchmark("js", countMatchingLines);
export {
  entry_default as default
};
//# sourceMappingURL=entry.js.map
