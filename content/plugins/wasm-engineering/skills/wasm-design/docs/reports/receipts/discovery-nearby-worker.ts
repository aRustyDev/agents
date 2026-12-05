import guestModule from "./guest.wasm";
import { load } from "./loader";

const MAX_INPUT_BYTES = 4096;
const decoder = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true });

let waitingForOverlap: ((observed: boolean) => void) | undefined;

async function observeOverlap(): Promise<boolean> {
  const partner = waitingForOverlap;
  if (partner) {
    waitingForOverlap = undefined;
    partner(true);
    return true;
  }

  const { promise, resolve } = Promise.withResolvers<boolean>();
  waitingForOverlap = resolve;
  const timer = setTimeout(() => resolve(false), 1000);
  try {
    return await promise;
  } finally {
    clearTimeout(timer);
    if (waitingForOverlap === resolve) waitingForOverlap = undefined;
  }
}

async function readInput(body: ReadableStream<Uint8Array> | null): Promise<Uint8Array | null> {
  if (!body) return new Uint8Array(0);

  const input = new Uint8Array(MAX_INPUT_BYTES);
  const reader = body.getReader();
  let length = 0;
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) return input.subarray(0, length);
      if (value.byteLength > input.byteLength - length) {
        await reader.cancel();
        return null;
      }
      input.set(value, length);
      length += value.byteLength;
    }
  } finally {
    reader.releaseLock();
  }
}

function guestView(memory: WebAssembly.Memory, pointer: number, length: number): Uint8Array {
  const buffer = memory.buffer;
  const offset = pointer >>> 0;
  if (offset + length > buffer.byteLength) {
    throw new RangeError("Guest buffer is outside linear memory");
  }
  return new Uint8Array(buffer, offset, length);
}

export default {
  async fetch(request: Request): Promise<Response> {
    const { pathname, searchParams } = new URL(request.url);
    if (pathname === "/health") return new Response("ready");
    if (pathname !== "/transform" || request.method !== "POST") {
      return new Response(null, { status: 404 });
    }

    const input = await readInput(request.body);
    if (!input) return Response.json({ error: "input_too_large" }, { status: 413 });
    const inputBytes = input.byteLength;
    if (inputBytes === 0) return Response.json({ error: "empty_input" }, { status: 400 });

    const requestedMode = searchParams.get("mode");
    const mode = requestedMode === "grow" ? 1 : requestedMode === "invalid-output" ? 2 : 0;

    try {
      const guest = load(guestModule);
      let inputPointer = 0;
      let outputPointer = 0;
      let growthBytes: number;
      let overlapObserved = false;
      let result: { value: string } | { error: string };
      let status = 200;

      try {
        inputPointer = guest.allocate(inputBytes);
        if (inputPointer === 0) throw new Error("Guest allocation failed");
        guestView(guest.memory, inputPointer, inputBytes).set(input);

        if (searchParams.get("overlap") === "1") overlapObserved = await observeOverlap();

        const previousSize = guest.memory.buffer.byteLength;
        outputPointer = guest.transform(inputPointer, inputBytes, mode);
        growthBytes = guest.memory.buffer.byteLength - previousSize;

        if (outputPointer === 0) {
          result = { error: "guest_rejected_input" };
          status = 422;
        } else {
          try {
            result = { value: decoder.decode(guestView(guest.memory, outputPointer, inputBytes)) };
          } catch {
            result = { error: "guest_output_error" };
            status = 500;
          }
        }
      } finally {
        if (outputPointer !== 0) guest.release(outputPointer, inputBytes);
        if (inputPointer !== 0) guest.release(inputPointer, inputBytes);
      }

      return Response.json({
        ...result,
        inputBytes,
        growthBytes,
        outstandingAllocations: guest.outstanding_allocations(),
        overlapObserved,
      }, { status });
    } catch {
      return Response.json({ error: "guest_runtime_error" }, { status: 500 });
    }
  },
};
