using Workerd = import "/workerd/workerd.capnp";
const config :Workerd.Config = (
  services = [(name = "probe", worker = (
    compatibilityDate = "2026-12-01",
    compatibilityFlags = [],
    modules = [
      (name = "worker.mjs", esModule = embed "worker.mjs"),
      (name = "unit.wasm", wasm = embed "unit.wasm"),
    ],
  ))],
);
