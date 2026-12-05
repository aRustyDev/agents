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
    let sum: number | undefined;
    const instance = await WebAssembly.instantiate(module, {
      ...go.importObject,
      fixture: {
        invoke() {
          // Go calls this import from main, with its runtime initialized.
          const { add } = instance.exports as Exports;
          sum = add(19, 23);
        },
      },
    });
    await go.run(instance);
    if (sum === undefined) throw new Error("Go did not call fixture.invoke");
    return new Response(String(sum));
  },
};
