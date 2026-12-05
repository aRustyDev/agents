var __defProp = Object.defineProperty;
var __name = (target, value) => __defProp(target, "name", { value, configurable: true });

// worker-optimized.mjs
import module from "./58eaaf5b836a020eae553c31eaf865e54b8c2421-optimized.wasm";

// workload.json
var iterations = 1e6;

// workload.mjs
function worker(compute) {
  return {
    fetch() {
      return new Response(String(compute(iterations) >>> 0));
    }
  };
}
__name(worker, "worker");

// worker-optimized.mjs
var { exports } = await WebAssembly.instantiate(module);
var worker_optimized_default = worker(exports.checksum);
export {
  worker_optimized_default as default
};
//# sourceMappingURL=worker-optimized.js.map
