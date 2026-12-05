import {readBoundedBody} from "../../worker-abi/boundary";
import {inputLimit} from "../benchmark-worker";

export function benchmark(variant: string, scan: (input: Uint8Array) => number | Promise<number>) {
  let isolate: string;
  let ordinal = 0;
  return {
    async fetch(request: Request, env: {VERSION: {id: string}}) {
      const path = new URL(request.url).pathname;
      if (path === "/health") return new Response("ready");
      const version = env.VERSION.id;
      if (path === "/which") return Response.json({variant, version});
      if (!(path === "/scan" || path.startsWith("/scan/")) || request.method !== "POST") return new Response(null, {status: 404});
      const bytes = await readBoundedBody(request, inputLimit);
      if (!bytes) return new Response(null, {status: 413});
      isolate ??= crypto.randomUUID();
      const invocation = ++ordinal;
      const matches = await scan(bytes);
      const trial = path.substring("/scan/".length);
      if (/^round-[1-4]-(js|rust|go|tinygo)-(first|warmup|warm)-(small|large)-[0-9]+$/.test(trial)) {
        console.log("benchmark trial " + trial);
      }
      return Response.json({variant, version, isolate, ordinal: invocation, colo: request.cf?.colo,
                            bytes: bytes.length, matches});
    }
  };
}
