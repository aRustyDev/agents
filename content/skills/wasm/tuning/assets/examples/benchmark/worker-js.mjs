import { worker } from "./workload.mjs";

function checksum(iterations) {
  let state = 1;
  let sum = 0;
  for (let i = 0; i < iterations; i++) {
    state = (Math.imul(state, 1664525) + 1013904223) | 0;
    sum = (sum + (state >>> 16)) | 0;
  }
  return sum;
}

export default worker(checksum);
