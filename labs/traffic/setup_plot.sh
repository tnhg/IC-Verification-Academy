#!/bin/bash
# Optional dependency for --full only. Keep Python packages local to this lab.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p .runtime/cache .runtime/tmp
export PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONDONTWRITEBYTECODE=1
export HOME="$PWD/.runtime/cache" TMPDIR="$PWD/.runtime/tmp"
python=../rtl/.venv/bin/python
test -x "$python" || python=/usr/bin/python3
"$python" -c 'import sys,platform; assert sys.version_info[:2] == (3,8) and platform.machine() == "x86_64"'
"$python" -m pip install --no-cache-dir --no-compile --only-binary=:all: --require-hashes \
    --target .runtime/plot -r plot-requirements.txt "$@"
