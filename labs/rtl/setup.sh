#!/usr/bin/env bash
# Tested on Ubuntu 20.04 x86-64 under WSL2. This only writes to labs/rtl.
set -euo pipefail
cd "$(dirname "$0")"
python3 -c 'import platform,sys; assert sys.version_info[:2] == (3, 8) and platform.machine() == "x86_64", "Requires Ubuntu x86-64 and Python 3.8"'
mkdir -p .cache/dist .runtime .runs
export PIP_CACHE_DIR="$PWD/.cache" PIP_DISABLE_PIP_VERSION_CHECK=1
deb=.cache/iv.deb
if [ ! -f "$deb" ]; then
  curl -fsSL --retry 3 --max-time 180 \
    https://archive.ubuntu.com/ubuntu/pool/universe/i/iverilog/iverilog_10.3-1build1_amd64.deb -o "$deb"
fi
echo "b609858c6338f6ef459d5599f0ded8088b517901c093204d32105814661767af  $deb" | sha256sum -c
dpkg-deb -x "$deb" .runtime
chmod +x bin/iverilog bin/vvp

python3 -m venv --without-pip .venv
wheel=.cache/pip-24.3.1-py3-none-any.whl
if [ ! -f "$wheel" ]; then
  python3 -m pip download -d .cache --no-deps pip==24.3.1
fi
echo "3790624780082365f47549d032f3770eeb2b1e8bd1f7b2e02dace1afa361b4ed  $wheel" | sha256sum -c
PYTHONPATH="$wheel" .venv/bin/python3 -m pip install --no-index "$wheel"
if python3 - <<'PY'
import hashlib
from pathlib import Path
files = {hashlib.sha256(p.read_bytes()).hexdigest() for p in Path('.cache/dist').glob('*') if p.is_file()}
expected = {r.split('sha256:')[1] for r in Path('requirements.txt').read_text().splitlines() if r}
raise SystemExit(0 if files >= expected else 1)
PY
then
  export PIP_NO_INDEX=1 PIP_FIND_LINKS="$PWD/.cache/dist"
fi
grep -E '^(setuptools|wheel|packaging)==' requirements.txt > .cache/build-requires.txt
.venv/bin/python3 -m pip install --require-hashes -r .cache/build-requires.txt
.venv/bin/python3 -m pip install --require-hashes --no-build-isolation -r requirements.txt
.venv/bin/python3 -m pip check
src=.venv/share/myhdl/cosimulation/icarus
lib=.runtime/usr/lib/x86_64-linux-gnu
gcc -fPIC -shared -O2 -I.runtime/usr/include/iverilog "$src/myhdl.c" "$src/myhdl_table.c" \
    -L"$lib" -lveriuser -lvpi -o "$lib/ivl/myhdl.vpi"
bin/iverilog -V > .cache/iverilog-version.txt
head -n 1 .cache/iverilog-version.txt
echo "Ready. Run: python3 run.py uart"
