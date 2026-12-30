"""Offline unpacker + optional explicit download of six pinned Ubuntu amd64 packages."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import tempfile
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / ".runs/packages"
PACKAGES = json.loads((ROOT / "packages.json").read_text("utf-8"))


def check_file(data, spec):
    if len(data) != spec["bytes"] or sha256(data).hexdigest() != spec["sha256"]:
        raise ValueError("Bad package size or hash: " + spec["file"])


def download(spec):
    # Keep the transfer small enough for links with short proxy timeouts.
    size, step = spec["bytes"], 512 * 1024

    def read(start):
        end = min(size, start + step)
        for base in ("https://archive.ubuntu.com/ubuntu/", "https://mirrors.aliyun.com/ubuntu/",
                     "https://mirrors.tuna.tsinghua.edu.cn/ubuntu/"):
            req = Request(base + spec["file"], headers={"Range": f"bytes={start}-{end-1}"})
            try:
                with urlopen(req, timeout=45) as resp:
                    count = size if resp.status == 200 else end - start
                    b = resp.read(count + 1)
                    if len(b) == count:
                        return b[start:end] if resp.status == 200 else b
            except OSError:
                continue
        raise OSError("Could not retrieve " + spec["file"] + f" at byte {start}")

    with ThreadPoolExecutor(6) as pool:
        data = b"".join(pool.map(read, range(0, size, step)))
    check_file(data, spec)
    return data


def prepare(cache=CACHE):
    cache.mkdir(parents=True, exist_ok=True)
    for name, spec in PACKAGES.items():
        f = cache / (name + ".deb")
        if not f.exists():
            print("Downloading", spec["file"], flush=True)
            with tempfile.TemporaryDirectory(dir=cache) as folder:
                tmp = Path(folder) / f.name
                tmp.write_bytes(download(spec))
                tmp.replace(f)
        check_file(f.read_bytes(), spec)
        print("Verified", f.name, spec["sha256"])


def unpack(work, log):
    # No apt install or shell startup scripts. Unpack into separate temporary trees.
    env = dict(PATH="/usr/bin:/bin", HOME=str(work), TMPDIR=str(work),
               LANG="C.UTF-8", PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1")
    for name, spec in PACKAGES.items():
        f = CACHE / (name + ".deb")
        if not f.is_file():
            raise FileNotFoundError("Run python labs/nmea/runtime.py to cache " + f.name)
        data = f.read_bytes()
        check_file(data, spec)
        print("DEB", name, spec["sha256"], file=log)
        dest = "noble" if name in ("libc6-base", "verilator-5020") else "compiler"
        subprocess.run(["dpkg-deb", "-x", "-", dest], cwd=work, env=env,
                       input=data, check=True, timeout=120, stdout=log, stderr=subprocess.STDOUT)
    tools = work / "bin"
    tools.mkdir()
    env.update(PATH=f"{tools}:/usr/bin:/bin", WD=str(work),
               VERILATOR_ROOT=str(work / "noble/usr/share/verilator"),
               CXXFLAGS="-std=c++20 -fcoroutines", LDFLAGS="-pthread")
    commands = {
        "verilator": 'lib="$WD/noble/usr/lib/x86_64-linux-gnu"\n'
                     'exec "$lib/ld-linux-x86-64.so.2" --library-path "$lib" '
                     '"$WD/noble/usr/bin/verilator_bin" "$@"',
        "g++": 'exec "$WD/compiler/usr/bin/x86_64-linux-gnu-g++-10" "$@"',
    }
    for name, code in commands.items():
        exe = tools / name
        exe.write_text("#!/bin/sh\n" + code + "\n", encoding="ascii")
        exe.chmod(0o755)
    return env


if __name__ == "__main__":
    prepare()
