"""Run the versioned success and rejection vectors as a downstream HTTP consumer."""

import argparse
import hashlib
import json
from datetime import datetime, timezone
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

QA = Path(__file__).resolve().parent
BOUNDARY = QA / "fixtures/boundary-v1.md"
VECTORS = QA / "fixtures/vectors-v1.json"
ARTIFACT = "target/wasm32-unknown-unknown/release/worker_abi.wasm"

def require(condition, diagnostic):
    if not condition:
        raise ValueError(diagnostic)

def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()

def consume(staged_skill):
    sys.path.insert(0, str(staged_skill / "tools"))
    from worker_scenarios import common, expect_json, local_worker, request, wrangler

    handoff = json.loads(VECTORS.read_text())
    require(handoff["schema_version"] == 1, "Unsupported vector format")
    require(handoff["boundary_version"] == "worker-utf8-core-v1", "Unsupported boundary version")
    name = "worker-abi"
    directory = staged_skill / "examples" / name
    env = dict(os.environ, WRANGLER_SEND_METRICS="false")
    binary = wrangler(name, env, install=False)
    checks = []
    with TemporaryDirectory(prefix="wasm-design-consumer-") as temp:
        env["WRANGLER_LOG_PATH"] = str(Path(temp) / "wrangler.log")
        with local_worker(binary, directory, env, Path(temp) / "worker.log") as port:
            for vector in handoff["vectors"]:
                payload = bytes.fromhex(vector["input_hex"])
                response = request(port, vector["path"], "POST", payload)
                body = expect_json(response, vector["status"])
                require(body == vector["response"],
                        f"{vector['id']}: {body!r} != {vector['response']!r}")
                checks.append({
                    "id": vector["id"], "method": "POST", "path": vector["path"],
                    "input_hex": vector["input_hex"], "status": response["status"], "body": body,
                })
        runtime = common(name, binary, env, "Rust core module with direct TypeScript ABI")

    return {
        "schema_version": 1, "boundary_version": handoff["boundary_version"],
        "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "contract_sha256": digest(BOUNDARY), "vectors_sha256": digest(VECTORS),
        "guest_sha256": digest(directory / ARTIFACT),
        "worker_source_sha256": digest(directory / "worker.ts"),
        **runtime,
        "lifecycle_from_contract_and_worker_source": {
            key: handoff[key] for key in ("initialization", "allocator", "cleanup")
        },
        "consumer_observations": checks,
        "status": "pass",
    }

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("staged_skill", type=Path)
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    result = consume(args.staged_skill.resolve(strict=True))
    args.receipt.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    for observation in result["consumer_observations"]:
        print(f"PASS {observation['id']}: HTTP {observation['status']}; "
              f"{observation['body']['outstandingAllocations']} live allocations")
