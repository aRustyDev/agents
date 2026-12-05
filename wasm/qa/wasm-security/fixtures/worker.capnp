using Workerd = import "/workerd/workerd.capnp";

const config :Workerd.Config = (
  services = [
    (name = "arithmetic", worker = .arithmetic),
    (name = "request", worker = .request),
  ],
);

const arithmetic :Workerd.Worker = (
  modules = [
    (name = "index.js", esModule = embed "modules/index.js"),
    (name = "arithmetic.js", esModule = embed "modules/arithmetic.js"),
    (name = "arithmetic_bg.wasm", wasm = embed "modules/arithmetic_bg.wasm"),
  ],
  compatibilityDate = "2026-12-01",
  compatibilityFlags = [],
);

const request :Workerd.Worker = (
  modules = [(name = "request.mjs", esModule = embed "request.mjs")],
  compatibilityDate = "2026-12-01",
  compatibilityFlags = [],
  bindings = [(name = "ARITHMETIC", service = "arithmetic")],
);
