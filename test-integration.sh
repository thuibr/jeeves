#!/bin/sh
# Local integration tests. Same tests CI runs, on a real Linux box.
# On macOS this skips cleanly: run it inside a Linux VM (Lima/OrbStack)
# or on a Linux box. No dependencies beyond python3.
set -eu

if [ "$(uname -s)" != "Linux" ]; then
    echo "integration tests require Linux, skipping (use a Linux VM)"
    exit 0
fi

command -v python3 >/dev/null || { echo "python3 not found"; exit 1; }

JEEVES_INTEGRATION=1 python3 -m unittest test_integration -v
