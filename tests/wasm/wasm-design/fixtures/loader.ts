export type Guest = WebAssembly.Exports & {
  memory: WebAssembly.Memory;
  allocate(length: number): number;
  transform(pointer: number, length: number, mode: number): number;
  release(pointer: number, length: number): void;
  outstanding_allocations(): number;
};

export function load(module: WebAssembly.Module): Guest {
  return new WebAssembly.Instance(module, {}).exports as Guest;
}
