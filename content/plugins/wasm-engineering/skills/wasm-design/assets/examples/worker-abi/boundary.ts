type Import = WebAssembly.ModuleImportDescriptor;

export class UnexpectedImports extends Error {
  constructor(public readonly entries: Import[]) {
    super("guest requires imports outside the declared allowlist");
  }
}

export function instantiateGuest(
  module: WebAssembly.Module,
  allowed: readonly Import[],
  imports: WebAssembly.Imports = {},
) {
  const unexpected = WebAssembly.Module.imports(module).filter((entry) =>
    !allowed.some((rule) =>
      rule.module === entry.module && rule.name === entry.name && rule.kind === entry.kind
    )
  );
  if (unexpected.length) throw new UnexpectedImports(unexpected);
  return new WebAssembly.Instance(module, imports);
}

// A null result means the body exceeded the limit, including chunked bodies.
export async function readBoundedBody(request: Request, limit: number) {
  const declared = Number(request.headers.get("content-length"));
  if (declared > limit) return null;
  if (!request.body) return new Uint8Array();

  const reader = request.body.getReader();
  const chunks: Uint8Array[] = [];
  let size = 0;
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > limit) {
        await reader.cancel().catch(() => {});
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

export function memoryView(memory: WebAssembly.Memory, pointer: number, length: number) {
  const buffer = memory.buffer;
  if (pointer <= 0 || pointer > buffer.byteLength - length) {
    throw new RangeError("guest buffer lies outside linear memory");
  }
  return new Uint8Array(buffer, pointer, length);
}
