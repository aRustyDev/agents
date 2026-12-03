import module from "./build/raw.wasm";
import { wasmWorker } from "./wasm-worker";

export default wasmWorker(module);
