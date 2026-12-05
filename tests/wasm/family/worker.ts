import "./build/wasm_exec.js";
import addModule from "./build/main.wasm";

declare const Go: new () => {
  importObject: WebAssembly.Imports;
  run(instance: WebAssembly.Instance): Promise<void>;
};

type AddExports = WebAssembly.Exports & {
  add(left: number, right: number): number;
};

function parseInt32(value: string): number | undefined {
  const integer = Number(value);
  if (/^-?\d+$/.test(value) && integer >= -2147483648 && integer <= 2147483647) {
    return integer;
  }
  return undefined;
}

export default {
  async fetch(request: Request): Promise<Response> {
    const { searchParams } = new URL(request.url);
    const left = parseInt32(searchParams.get("left") ?? "19");
    const right = parseInt32(searchParams.get("right") ?? "23");
    if (left === undefined || right === undefined) {
      return new Response("left and right must be signed 32-bit integers", { status: 400 });
    }

    const go = new Go();
    const instance = await WebAssembly.instantiate(addModule, go.importObject);
    // TinyGo's shim runs the reactor's _initialize before add is called.
    await go.run(instance);
    const { add } = instance.exports as AddExports;
    return new Response(String(add(left, right)));
  },
};
