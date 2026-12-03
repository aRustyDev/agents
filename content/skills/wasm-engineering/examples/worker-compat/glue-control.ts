import "./build/wasm_exec.js";
import guest from "./build/main.wasm";
declare const Go: new () => {importObject: WebAssembly.Imports};

export default {
  async fetch(request: Request) {
    if (new URL(request.url).pathname === "/health") return new Response("ready");
    const imports: WebAssembly.Imports = {...new Go().importObject, fixture: {invoke() {}}};
    const missing = WebAssembly.Module.imports(guest).filter(
      entry => typeof imports[entry.module]?.[entry.name] !== entry.kind
    );
    try {
      await WebAssembly.instantiate(guest, imports);
    } catch (error) {
      if (!(error instanceof Error)) throw error;
      return Response.json({phase: "instantiate", kind: error.name, message: error.message, missing}, {status: 422});
    }
    return new Response("unexpected successful instantiation");
  }
};
