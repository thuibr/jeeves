#!/bin/sh
# Local integration tests. Same tests CI runs, on a real Linux box.
# On macOS this skips cleanly: run it inside a Linux VM (Lima/OrbStack)
# or on a Linux box. No dependencies beyond go, unshare, and git.
set -eu

if [ "$(uname -s)" != "Linux" ]; then
    echo "integration tests require Linux, skipping (use a Linux VM)"
    exit 0
fi

command -v go >/dev/null || { echo "go not found"; exit 1; }
command -v unshare >/dev/null || { echo "unshare not found"; exit 1; }
command -v git >/dev/null || { echo "git not found"; exit 1; }

# Landlock needs kernel 5.13+. Warn, do not fail: tests skip themselves.
kernel=$(uname -r | cut -d. -f1,2)
echo "kernel $kernel, running integration tests"

go test -tags=integration -count=1 -v ./...
