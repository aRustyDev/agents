import candidate from "./unexpected.wasm";
import { instantiateGuest, UnexpectedImports } from "../worker-abi/boundary";

export default {
  fetch(request: Request): Response {
    const url = new URL(request.url);
    if (url.pathname === "/health") return new Response("ready");
    let guestStarted = false;
    try {
      const allowlist = url.searchParams.get("allow") === "1"
        ? [{ module: "fixture", name: "unexpected", kind: "function" } as const]
        : [];
      instantiateGuest(candidate, allowlist, {
        fixture: { unexpected: () => { guestStarted = true; } },
      });
      return Response.json({ guestStarted });
    } catch (error) {
      if (!(error instanceof UnexpectedImports)) throw error;
      return Response.json({ guestStarted, rejected: error.entries }, { status: 403 });
    }
  },
};
