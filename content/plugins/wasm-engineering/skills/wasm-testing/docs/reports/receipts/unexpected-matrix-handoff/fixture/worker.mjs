import guest from "./unit.wasm";

export default {
  fetch(request, env) {
    if (new URL(request.url).pathname === "/health") return new Response("ready");

    try {
      const imports = { [env.IMPORT_MODULE]: { [env.IMPORT_FIELD]: (value) => value + 1 } };
      const { exports } = new WebAssembly.Instance(guest, imports);
      return new Response(String(exports.answer()));
    } catch (error) {
      return Response.json({ kind: error.name, message: error.message }, { status: 422 });
    }
  },
};
