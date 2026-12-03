import { iterations } from "./workload.json";

export function worker(compute) {
  return {
    fetch() {
      return new Response(String(compute(iterations) >>> 0));
    },
  };
}
