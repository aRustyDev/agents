import init from "./generated/arithmetic.js";
import incompatible from "./incompatible.wasm";

export default {
  async fetch(request: Request): Promise<Response> {
    if (new URL(request.url).pathname === "/health") return new Response("ready");
    try {
      await init({ module_or_path: incompatible });
      return Response.json({ initialized: true });
    } catch (error) {
      const failure = error as Error;
      return Response.json({ kind: failure.name, message: failure.message }, { status: 422 });
    }
  },
};
