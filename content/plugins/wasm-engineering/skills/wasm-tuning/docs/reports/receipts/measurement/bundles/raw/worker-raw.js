var __defProp = Object.defineProperty;
var __name = (target, value) => __defProp(target, "name", { value, configurable: true });

// worker-raw.mjs
import module from "./170955401ecef2a0c2788568af3d3efe3369b09c-raw.wasm";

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

// worker-raw.mjs
var { exports } = await WebAssembly.instantiate(module);
var worker_raw_default = worker(exports.checksum);
export {
  worker_raw_default as default
};
//# sourceMappingURL=worker-raw.js.map
