import module from "./build/optimized.wasm";
import { wasmWorker } from "./wasm-worker";

export default wasmWorker(module);
