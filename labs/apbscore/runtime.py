"""Verify the private Debian Verilator/Z3 packages. GCC 10 comes from the nmea cache."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import tempfile
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / ".runs/packages"
NMEA = ROOT.parent / "nmea"


def manifests():
    data = (ROOT / "packages.json").read_bytes()
    gcc = (NMEA / "packages.json").read_bytes()
    if sha256(data).hexdigest() != "a8680934e9354f522860f03a752f1201be20029e179efb2064d63da147cda9d0":
        raise ValueError("Unexpected Debian manifest")
    if sha256(gcc.replace(b"\r\n", b"\n")).hexdigest() != "a40e4f4b6feb3af76797446c4e2c97bcb0b87b6c8af2d51e841d3373ff5788fc":
        raise ValueError("Unexpected nmea GCC manifest")
    return json.loads(data), {k: v for k, v in json.loads(gcc).items() if k not in ("libc6-base", "verilator-5020")}


def verify(data, spec):
    if len(data) != spec["bytes"] or sha256(data).hexdigest() != spec["sha256"]:
        raise ValueError("Unexpected artifact bytes: " + spec["file"])
    return data


def download(spec):
    for base in ("https://deb.debian.org/debian/", "https://ftp.debian.org/debian/",
                 "https://mirrors.tuna.tsinghua.edu.cn/debian/"):
        try:
            with urlopen(base + spec["file"], timeout=90) as response:
                return verify(response.read(spec["bytes"] + 1), spec)
        except (OSError, ValueError) as error:
            print(base, error, flush=True)
    raise OSError("No matching download for " + spec["file"])


def packages(prepare=False):
    debs, gcc = manifests()
    for name, spec in {**gcc, **debs}.items():
        path = (NMEA / ".runs/packages" if name in gcc else CACHE) / (name + ".deb")
        if not path.is_file():
            if name in gcc:
                raise FileNotFoundError("Run python labs/nmea/runtime.py first")
            if not prepare:
                raise FileNotFoundError("Run python labs/apbscore/runtime.py first")
            print("Downloading", spec["file"], flush=True)
            with tempfile.TemporaryDirectory(dir=CACHE) as folder:
                tmp = Path(folder) / path.name
                tmp.write_bytes(download(spec))
                tmp.replace(path)
        yield name, verify(path.read_bytes(), spec), "compiler" if name in gcc else "tools"


def stage(work, log):
    env = dict(HOME=str(work), TMPDIR=str(work), LANG="C.UTF-8", PATH="/usr/bin:/bin",
               PYTHONDONTWRITEBYTECODE="1")
    for name, data, target in packages():
        print("DEB", name, sha256(data).hexdigest(), file=log, flush=True)
        subprocess.run(["dpkg-deb", "-x", "-", target], env=env, cwd=work, input=data, check=True,
                       timeout=90, stdout=log, stderr=subprocess.STDOUT)
    tools = work / "bin"
    tools.mkdir()
    env.update(PATH=f"{tools}:/usr/bin:/bin", WD=str(work), VERILATOR_ROOT=str(work/"tools/usr/share/verilator"),
               CXXFLAGS="-std=c++20 -fcoroutines", LDFLAGS="-pthread")
    for name, target in [("verilator", "verilator_bin"), ("z3", "z3"), ("g++", "g++")]:
        script = "#!/bin/sh\n"
        if name == "g++":
            script += 'exec "$WD/compiler/usr/bin/x86_64-linux-gnu-g++-10" "$@"\n'
        else:
            script += 'lib="$WD/tools/usr/lib/x86_64-linux-gnu"\n'
            script += f'exec "$lib/ld-linux-x86-64.so.2" --library-path "$lib" "$WD/tools/usr/bin/{target}" "$@"\n'
        exe = tools / name
        exe.write_text(script)
        exe.chmod(0o755)
    return env


if __name__ == "__main__":
    CACHE.mkdir(exist_ok=True, parents=True)
    for name, data, _ in packages(True):
        print("Verified", name, sha256(data).hexdigest(), flush=True)
