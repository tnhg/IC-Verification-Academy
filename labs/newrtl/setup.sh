#!/usr/bin/env bash
# Ubuntu x86-64. Install only beneath labs/newrtl/ using pinned downloads.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p .cache .runtime
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1
export PIP_CACHE_DIR="$PWD/.cache/pip"

fetch() {
    if [ ! -f ".cache/$1" ]; then
        curl -fsSL --retry 2 --connect-timeout 20 --max-time 600 "$2" -o ".cache/$1.part"
        echo "$3  .cache/$1.part" | sha256sum -c
        mv ".cache/$1.part" ".cache/$1"
    fi
    echo "$3  .cache/$1" | sha256sum -c
}

base=https://conda.anaconda.org/conda-forge/linux-64
fetch iv12.conda "$base/iverilog-12.0-ha738cfc_1.conda" \
    eff375a99f1a5157ef38db41bc41a6dbb243be38a096d4e99783d24fe871373e
fetch libstdcxx-14.3.0-h934c35e_20.conda "$base/libstdcxx-14.3.0-h934c35e_20.conda" \
    83447d514a21052674806585721fef05979dd6700ca199dbfdef713b6113cb2b
fetch libgcc-14.3.0-he0feb66_20.conda "$base/libgcc-14.3.0-he0feb66_20.conda" \
    ee549953022da53692ae9a5da17a5d4a1829b9a173b68433e529279f0d2f9305
python3 unpack.py .cache/iv12.conda
python3 unpack.py .cache/libstdcxx-14.3.0-h934c35e_20.conda
python3 unpack.py .cache/libgcc-14.3.0-he0feb66_20.conda
fetch py311.tar.gz \
    https://github.com/astral-sh/python-build-standalone/releases/download/20250918/cpython-3.11.13%2B20250918-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz \
    511ceceeff184ad742a35583755f5070c0274cc0f0bb5c9218abd939240a2146
tar --no-same-owner -xzf .cache/py311.tar.gz -C .runtime

py=.runtime/python/bin/python3
if [ "$(find .cache -maxdepth 1 -name '*.whl' | wc -l)" -eq 3 ]; then
    export PIP_NO_INDEX=1 PIP_FIND_LINKS="$PWD/.cache"
fi
"$py" -m pip install --only-binary=:all: --require-hashes -r requirements.txt
"$py" -c 'import sys, cocotb, numpy; print(sys.version.split()[0], cocotb.__version__, numpy.__version__)'
