"""Check read-only OpenLore serving using a temporary SSH identity."""
import argparse
import os
from pathlib import Path
import socket
import re
import subprocess
from tempfile import TemporaryDirectory
import time
from layout import PACKAGE
from sources import ROOT, read_json, write_json


def verify(source, paths):
    with TemporaryDirectory(prefix="wasm-openlore-") as temp:
        state = Path(temp)
        identity, host_key = state / "reader", state / "host-key"
        for key in (identity, host_key):
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", key],
                           check=True, capture_output=True)
        config = read_json(PACKAGE / "lore.json")
        config["identities"] = [{"name": "fixture-reader", "roles": ["wasm-reader"],
                                 "public_key": identity.with_suffix(".pub").read_text().strip()}]
        auth = state / "lore.json"
        write_json(auth, config)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        known = state / "known_hosts"
        known.write_text(f"[127.0.0.1]:{port} " + host_key.with_suffix(".pub").read_text())
        command = ["openlore", "-config", PACKAGE / "openlore.yml", "-auth", auth,
                   "-host-key", host_key, "-port", str(port), str(source)]
        ssh = ["ssh", "-T", "-i", identity, "-p", str(port), "-o", "BatchMode=yes",
               "-o", "IdentitiesOnly=yes", "-o", "ConnectTimeout=2",
               "-o", f"UserKnownHostsFile={known}", "-o", "StrictHostKeyChecking=yes",
               "fixture-reader@127.0.0.1"]
        with (state / "server.log").open("w+") as log:
            server = subprocess.Popen(command, cwd=state, stdout=log, stderr=log)
            try:
                return query(source, paths, ssh, server, log)
            finally:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait()


def query(source, paths, ssh, server, log):
    def run(remote):
        return subprocess.run([*ssh, remote], check=False, text=True,
                              capture_output=True, timeout=5)

    for _ in range(30):
        probe = run("ls /docs/refs")
        if probe.returncode == 0 and "index.md" in probe.stdout:
            break
        if server.poll() is not None:
            log.seek(0)
            raise RuntimeError(log.read())
        time.sleep(.2)
    else:
        raise RuntimeError(f"OpenLore docsets unavailable: {probe.stderr} {probe.stdout}")

    result = {"docset_listing": probe.stdout.strip(), "read": []}
    for path in dict.fromkeys(("/docs/refs/index.md", *paths)):
        read = run(f"cat {path}")
        actual = (source / path.lstrip("/")).read_text().strip()
        if read.returncode or actual not in read.stdout:
            raise RuntimeError(f"OpenLore content mismatch for {path}: {read.stdout} {read.stderr}")
        result["read"].append(path)
    first, second = [source / path.lstrip("/") for path in paths]
    if f"({os.path.relpath(second, first.parent)})" not in first.read_text():
        raise RuntimeError("The tested source contains no relative link to the tested target")
    result["cross_topic_link"] = {"source": paths[0], "target": paths[1]}
    denied = run("cat /lore.json")
    if denied.returncode == 0 or '"docsets"' in denied.stdout:
        raise RuntimeError("OpenLore served a path outside the reader's grant")
    result["outside_grant_denied"] = True
    binary = subprocess.check_output(["which", "openlore"], text=True).strip()
    result["version"] = subprocess.check_output(["go", "version", "-m", binary],
                                                text=True).splitlines()[2].strip().split()[2]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--pilot", action="store_true")
    args = parser.parse_args()
    source = PACKAGE / "tests/pilot" if args.pilot else ROOT
    if args.pilot:
        paths = ("cloudflare/host.md", "wasm/binary.md")
    else:
        guide = re.search(r"\]\(([^()]+\.md)\)", (source / "docs/refs/index.md").read_text())
        if not guide:
            raise ValueError(f"No guide linked from {source}/docs/refs/index.md")
        paths = ("index.md", guide[1])
    write_json(args.output, verify(source, [f"/docs/refs/{path}" for path in paths]))


if __name__ == "__main__":
    main()
