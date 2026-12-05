import "./build/wasm_exec.js";
import wasm from "./build/main.wasm";

declare const Go: new () => {
  importObject: WebAssembly.Imports;
  run(instance: WebAssembly.Instance): Promise<void>;
};

type Exports = WebAssembly.Exports & {
  add(left: number, right: number): number;
};

export default {
  async fetch(): Promise<Response> {
    const go = new Go();
    const instance = await WebAssembly.instantiate(wasm, go.importObject);
    // TinyGo's shim calls _initialize for this reactor.
    await go.run(instance);
    const { add } = instance.exports as Exports;
    return new Response(String(add(19, 23)));
  },
};
