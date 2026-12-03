import module from "./build/optimized.wasm";
import { worker } from "./workload.mjs";

const { exports } = await WebAssembly.instantiate(module);
export default worker(exports.checksum);
