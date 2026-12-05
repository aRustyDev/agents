import { readBoundedBody } from "../worker-abi/boundary";
import { inputLimit } from "./benchmark-worker";
import { countMatchingLines } from "./worker-js";

export default {
  async fetch(request: Request): Promise<Response> {
    if (request.method !== "POST") return new Response(null, { status: 405 });
    const body = await readBoundedBody(request, inputLimit);
    if (body === null) return new Response(null, { status: 413 });

    const arm = request.headers.get("x-scan-arm");
    if (arm !== "scan" && arm !== "noop") return new Response(null, { status: 400 });
    const matches = arm === "scan" ? countMatchingLines(body) : 1025;
    return Response.json({ matches, bytes: body.length }, { headers: { "x-scan-arm": arm } });
  },
};
