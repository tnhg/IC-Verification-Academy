#!/usr/bin/env bash
# Only unpack the simulator locally. The cocotb runtime is shared with labs/rtl.
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -x ../rtl/.venv/bin/python3 ]; then
  echo "First prepare the shared cocotb Python environment: bash labs/rtl/setup.sh"
  exit 1
fi
mkdir -p .runtime .cache
if [ ! -f .cache/iv.deb ]; then
  curl -fsSL --retry 3 --max-time 180 \
    https://deb.debian.org/debian/pool/main/i/iverilog/iverilog_11.0-1_amd64.deb -o .cache/iv.deb
fi
echo '337d0f723aba0f56651b47ae0e240077f076b3128bc7be0237f84a1aafc2ccf8  .cache/iv.deb' | sha256sum -c
dpkg-deb -x .cache/iv.deb .runtime
.runtime/usr/bin/iverilog -B "$PWD/.runtime/usr/lib/x86_64-linux-gnu/ivl" -V > .cache/iverilog-version.txt
head -n 1 .cache/iverilog-version.txt
../rtl/.venv/bin/python3 -c 'import cocotb; assert cocotb.__version__ == "1.9.2"; print("cocotb", cocotb.__version__)'
