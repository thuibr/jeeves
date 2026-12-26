#!/bin/sh
# Local integration tests. Same tests CI runs, on a real Linux box.
# On macOS this skips cleanly: run it inside a Linux VM (Lima/OrbStack)
# or on a Linux box. No dependencies beyond go.
set -eu

if [ "$(uname -s)" != "Linux" ]; then
    echo "integration tests require Linux, skipping (use a Linux VM)"
    exit 0
fi

command -v go >/dev/null || { echo "go not found"; exit 1; }

go test -tags=integration -count=1 -v ./...
