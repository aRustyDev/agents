import module from "./unit.wasm";

export default {
  test() {
    const instance = new WebAssembly.Instance(module, {
      fixture: { next: (value) => value + 1 },
    });
    const answer = instance.exports.answer();
    if (answer !== 42) throw new Error(`Unexpected answer: ${answer}`);
    console.log(answer);
  },
};
