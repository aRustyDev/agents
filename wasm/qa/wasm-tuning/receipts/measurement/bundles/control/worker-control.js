var __defProp = Object.defineProperty;
var __name = (target, value) => __defProp(target, "name", { value, configurable: true });

// worker-control.mjs
import module from "./75fdd10772c345f111873f32c78552dc1f2bf590-control.wasm";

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

// worker-control.mjs
var { exports } = await WebAssembly.instantiate(module);
var worker_control_default = worker(exports.checksum);
export {
  worker_control_default as default
};
//# sourceMappingURL=worker-control.js.map
