"""Read effective Codex skill discovery metadata for both staged projects."""

import json
from pathlib import Path
import subprocess
import sys

root = Path(sys.argv[1]).resolve()
projects = [root / f"chat-{case}" for case in ("positive", "nearby")]
with subprocess.Popen(["codex", "app-server", "--listen", "stdio://"], cwd=projects[0],
                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as server:
    def send(message):
        server.stdin.write(json.dumps(message) + "\n")
        server.stdin.flush()

    def response(request_id):
        for line in server.stdout:
            event = json.loads(line)
            if event.get("id") == request_id:
                return event["result"]
        raise RuntimeError("Codex app-server closed before responding")

    try:
        send({"id": 0, "method": "initialize",
              "params": {"clientInfo": {"name": "wasm-debugging-qa", "version": "1"}}})
        response(0)
        send({"method": "initialized"})
        send({"id": 1, "method": "skills/list",
              "params": {"cwds": list(map(str, projects)), "forceReload": True}})
        result = []
        for item in response(1)["data"]:
            skills = item["skills"]
            result.append({
                "cwd": item["cwd"], "skill_count": len(skills),
                "wasm_skills": [
                    {key: skill[key] for key in ("name", "path", "scope", "enabled")}
                    for skill in skills if skill["name"].startswith("wasm-")
                ],
            })
        print(json.dumps(result, indent=2))
    finally:
        server.terminate()
        server.wait(timeout=10)
