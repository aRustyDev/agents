import "./build/wasm_exec.js";
import addModule from "./build/main.wasm";

declare const Go: new () => {
  importObject: WebAssembly.Imports;
  run(instance: WebAssembly.Instance): Promise<void>;
};

type AddExports = WebAssembly.Exports & {
  add(left: number, right: number): number;
};

export default {
  async fetch(): Promise<Response> {
    const go = new Go();
    const instance = await WebAssembly.instantiate(addModule, go.importObject);
    // TinyGo's shim calls the reactor's _initialize export.
    await go.run(instance);

    const { add } = instance.exports as AddExports;
    return new Response(String(add(19, 23)));
  },
};
