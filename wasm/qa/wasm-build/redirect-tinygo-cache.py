from pathlib import Path
import sys

source, output = map(Path, sys.argv[1:])
original = source.read_bytes()
old = b"/Library/Caches"
if original.count(old) != 1:
    raise SystemExit("Expected a single macOS cache path in TinyGo 0.45.0")
for counter in range(65536):
    cache = Path("/tmp") / f"{counter:04x}"
    try:
        cache.mkdir(mode=0o700)
        break
    except FileExistsError:
        continue
else:
    raise SystemExit("No four-character scratch cache name available")
new = f"/../../tmp/{cache.name}".encode()
assert len(new) == len(old)
output.write_bytes(original.replace(old, new))
output.chmod(0o700)
print(cache.resolve())
