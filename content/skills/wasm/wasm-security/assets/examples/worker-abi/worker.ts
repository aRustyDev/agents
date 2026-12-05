import module from "./target/wasm32-unknown-unknown/release/worker_abi.wasm";

import { instantiateGuest, memoryView, readBoundedBody } from "./boundary";

type Guest = WebAssembly.Exports & {
  memory: WebAssembly.Memory;
  allocate(length: number): number;
  release(pointer: number, length: number): void;
  transform(pointer: number, length: number, mode: number): number;
  outstanding_allocations(): number;
};

let pendingOverlap = 0;

export default {
  async fetch(request: Request): Promise<Response> {
    const url = new URL(request.url);
    if (url.pathname === "/health") return new Response("ready");
    if (url.pathname !== "/transform" || request.method !== "POST") {
      return new Response(null, { status: 404 });
    }

    const input = await readBoundedBody(request, 4096);
    if (input === null) {
      return Response.json({ error: "input_too_large", guestStarted: false }, { status: 413 });
    }
    if (input.length === 0) {
      return Response.json({ error: "input_length" }, { status: 400 });
    }

    const guest = instantiateGuest(module, []).exports as Guest;
    const length = input.byteLength;
    let source = 0;
    let output = 0;
    let status = 200;
    let overlapObserved = false;
    let growthBytes = 0;
    let result: { value: string } | { error: string };

    try {
      source = guest.allocate(length);
      memoryView(guest.memory, source, length).set(input);
      if (url.searchParams.get("overlap") === "1") {
        pendingOverlap++;
        try {
          await new Promise((resolve) => setTimeout(resolve, 100));
          overlapObserved = pendingOverlap > 1;
        } finally {
          pendingOverlap--;
        }
      }
      const mode = url.searchParams.get("mode");
      const beforeTransform = guest.memory.buffer.byteLength;
      output = guest.transform(source, length, mode === "grow" ? 1 : mode === "invalid-output" ? 2 : 0);
      growthBytes = guest.memory.buffer.byteLength - beforeTransform;
      if (output === 0) {
        status = 422;
        result = { error: "guest_rejected_input" };
      } else {
        // Read memory.buffer again after the guest call, which may grow memory.
        const value = new TextDecoder("utf-8", { fatal: true }).decode(memoryView(guest.memory, output, length));
        result = { value };
      }
    } catch {
      status = 500;
      result = { error: "guest_output_error" };
    } finally {
      if (output !== 0) guest.release(output, length);
      if (source !== 0) guest.release(source, length);
    }

    return Response.json({
      ...result,
      inputBytes: length,
      growthBytes,
      outstandingAllocations: guest.outstanding_allocations(),
      overlapObserved,
    }, { status });
  },
};
