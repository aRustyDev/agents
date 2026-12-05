#!/bin/bash
set -euo pipefail

# Run inside the prepared Worker fixture directory.
: "${WORKERD:=workerd}"
"$WORKERD" test worker.capnp requests
