import {memoryView} from "../../worker-abi/boundary";

type Scanner = WebAssembly.Exports & {
  input_pointer(): number;
  count_warn_lines(length: number): number;
};

declare const Go: new () => {
  importObject: WebAssembly.Imports;
  run(instance: WebAssembly.Instance): Promise<void>;
};

export function goScanner(module: WebAssembly.Module, reactor: boolean) {
  return async (bytes: Uint8Array) => {
    const go = new Go();
    let matches: number | undefined;
    function scan() {
      const guest = instance.exports as Scanner;
      const memory = guest[reactor ? "memory" : "mem"] as WebAssembly.Memory;
      memoryView(memory, guest.input_pointer(), bytes.length).set(bytes);
      matches = guest.count_warn_lines(bytes.length);
    }
    const imports = reactor ? go.importObject : {...go.importObject, fixture: {invoke: scan}};
    const instance = await WebAssembly.instantiate(module, imports);
    await go.run(instance);
    if (reactor) scan();
    if (matches === undefined) throw new Error("guest did not invoke scanner");
    return matches;
  };
}
