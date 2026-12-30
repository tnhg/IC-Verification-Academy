#!/usr/bin/env bash
# Ubuntu 20.04 x86-64. Keep lint isolated. The simulator is already pinned
# in the newrtl lab and is used read-only by this project.
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -x ../newrtl/.runtime/icarus/bin/iverilog ] || [ ! -x ../newrtl/.runtime/python/bin/python3 ]; then
    echo "Prepare Icarus and cocotb first: bash labs/newrtl/setup.sh" >&2
    exit 1
fi
mkdir -p .cache .runtime
if [ ! -f .cache/verilator.deb ]; then
    curl -fsSL --retry 3 --connect-timeout 15 --max-time 360 \
        https://deb.debian.org/debian/pool/main/v/verilator/verilator_4.038-1_amd64.deb \
        -o .cache/verilator.deb.part
    mv .cache/verilator.deb.part .cache/verilator.deb
fi
echo "7f0173c954b7175f2e28d2d60a6f43d6d94c97ca593a7cc4de7023d91769ced5  .cache/verilator.deb" | sha256sum -c
dpkg-deb -x .cache/verilator.deb .runtime
export VERILATOR_ROOT="$PWD/.runtime/usr/share/verilator"
.runtime/usr/bin/verilator_bin --version
