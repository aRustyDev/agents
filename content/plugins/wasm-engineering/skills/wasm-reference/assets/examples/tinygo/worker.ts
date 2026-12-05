import "./build/wasm_exec.js";
import module from "./build/main.wasm";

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
    const instance = await WebAssembly.instantiate(module, go.importObject);
    // For this reactor, TinyGo's glue calls _initialize and returns.
    await go.run(instance);
    const { add } = instance.exports as Exports;
    return new Response(String(add(19, 23)));
  },
};
