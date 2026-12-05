import { instantiateGuest, memoryView } from "../worker-abi/boundary";
import { benchmarkWorker } from "./benchmark-worker";

type Guest = WebAssembly.Exports & {
  memory: WebAssembly.Memory;
  input_pointer(): number;
  count_warn_lines(length: number): number;
};

export function wasmCounter(module: WebAssembly.Module) {
  return (bytes: Uint8Array) => {
    const guest = instantiateGuest(module, []).exports as Guest;
    memoryView(guest.memory, guest.input_pointer(), bytes.length).set(bytes);
    return guest.count_warn_lines(bytes.length);
  };
}

export function wasmWorker(module: WebAssembly.Module) {
  return benchmarkWorker(wasmCounter(module));
}
