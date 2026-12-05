import { benchmarkWorker } from "./benchmark-worker";

export function countMatchingLines(bytes: Uint8Array) {
  let matches = 0;
  let start = 0;
  while (start < bytes.length) {
    if (bytes[start] === 87 && bytes[start + 1] === 65 && bytes[start + 2] === 82
      && bytes[start + 3] === 78 && bytes[start + 4] === 32) {
      matches++;
    }
    while (start < bytes.length && bytes[start] !== 10) start++;
    start++;
  }
  return matches;
}

export default benchmarkWorker(countMatchingLines);
