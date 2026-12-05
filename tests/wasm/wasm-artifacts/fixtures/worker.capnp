using Workerd = import "/workerd/workerd.capnp";

const config :Workerd.Config = (
  services = [
    (name = "fixture", worker = .worker),
    (name = "requests", worker = .requests),
  ],
);

const worker :Workerd.Worker = (
  modules = [
    (name = "worker.mjs", esModule = embed "worker.mjs"),
    (name = "guest.wasm", wasm = embed "guest.wasm"),
  ],
  compatibilityDate = "2026-12-01",
  compatibilityFlags = [],
);

const requests :Workerd.Worker = (
  modules = [(name = "request.mjs", esModule = embed "request.mjs")],
  compatibilityDate = "2026-12-01",
  compatibilityFlags = [],
  bindings = [(name = "FIXTURE", service = "fixture")],
);
