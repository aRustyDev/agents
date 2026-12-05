import guest from "./guest.wasm";

const shared = new WebAssembly.Instance(guest);

export default {
  fetch(request) {
    const fresh = new URL(request.url).pathname === "/fresh";
    const instance = fresh ? new WebAssembly.Instance(guest) : shared;
    try {
      return Response.json({ value: instance.exports.step() });
    } catch (error) {
      return Response.json({ kind: error.name, message: error.message }, { status: 500 });
    }
  },
};
