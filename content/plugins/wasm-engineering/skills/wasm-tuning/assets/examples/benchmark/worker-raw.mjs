import module from "./build/raw.wasm";
import { worker } from "./workload.mjs";

const { exports } = await WebAssembly.instantiate(module);
export default worker(exports.checksum);
