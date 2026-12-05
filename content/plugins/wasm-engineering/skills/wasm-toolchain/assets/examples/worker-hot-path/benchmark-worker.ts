import { readBoundedBody } from "../worker-abi/boundary";

export const inputLimit = 256 * 1024;

export function benchmarkWorker(count: (bytes: Uint8Array) => number) {
  return {
    async fetch(request: Request): Promise<Response> {
      if (new URL(request.url).pathname === "/health") return new Response("ready");
      if (request.method !== "POST") return new Response(null, { status: 405 });
      const bytes = await readBoundedBody(request, inputLimit);
      if (bytes === null) return new Response(null, { status: 413 });
      return Response.json({ matches: count(bytes), bytes: bytes.length });
    },
  };
}
