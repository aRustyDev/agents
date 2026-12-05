var __defProp = Object.defineProperty;
var __name = (target, value) => __defProp(target, "name", { value, configurable: true });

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

// worker-js.mjs
function checksum(iterations2) {
  let state = 1;
  let sum = 0;
  for (let i = 0; i < iterations2; i++) {
    state = Math.imul(state, 1664525) + 1013904223 | 0;
    sum = sum + (state >>> 16) | 0;
  }
  return sum;
}
__name(checksum, "checksum");
var worker_js_default = worker(checksum);
export {
  worker_js_default as default
};
//# sourceMappingURL=worker-js.js.map
