import "./build/wasm_exec.js";
import reactor from "./build/main.wasm";

declare const Go: new () => {
  importObject: WebAssembly.Imports;
  run(instance: WebAssembly.Instance): Promise<void>;
};

type ReactorExports = WebAssembly.Exports & { add(a: number, b: number): number };

export default {
  async fetch(request: Request): Promise<Response> {
    const query = new URL(request.url).searchParams;
    const left = Number(query.get("left") ?? 19);
    const right = Number(query.get("right") ?? 23);
    if (!(reactor instanceof WebAssembly.Module)) {
      throw new TypeError("Wrangler did not supply a compiled Wasm module");
    }

    const go = new Go();
    const instance = await WebAssembly.instantiate(reactor, go.importObject);
    await go.run(instance);

    const { add } = instance.exports as ReactorExports;
    return new Response(String(add(left, right)));
  },
};
