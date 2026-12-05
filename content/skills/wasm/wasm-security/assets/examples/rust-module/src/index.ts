import init, { add } from "../generated/arithmetic.js";
import module from "../generated/arithmetic_bg.wasm";

await init({ module_or_path: module });

export default {
  fetch() {
    return new Response(String(add(20, 22)));
  },
};
