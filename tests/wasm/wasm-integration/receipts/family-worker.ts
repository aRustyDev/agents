import "./build/wasm_exec.js";
import addModule from "./build/main.wasm";

declare const Go: new () => {
  importObject: WebAssembly.Imports;
  run(instance: WebAssembly.Instance): Promise<void>;
};

type AddExports = WebAssembly.Exports & {
  add(left: number, right: number): number;
};

function parseInt32(value: string): number {
  const parsed = Number(value);
  if (!/^-?\d+$/.test(value) || parsed < -2147483648 || parsed > 2147483647) {
    return NaN;
  }
  return parsed;
}

export default {
  async fetch(request: Request): Promise<Response> {
    const params = new URL(request.url).searchParams;
    const left = parseInt32(params.get("a") ?? "19");
    const right = parseInt32(params.get("b") ?? "23");
    if (Number.isNaN(left) || Number.isNaN(right)) {
      return new Response("a and b must be signed 32-bit integers", { status: 400 });
    }

    const go = new Go();
    const instance = await WebAssembly.instantiate(addModule, go.importObject);
    // The TinyGo shim calls the reactor's _initialize export.
    await go.run(instance);
    const { add } = instance.exports as AddExports;
    return new Response(String(add(left, right)));
  },
};
