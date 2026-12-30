"""Optional Debian trixie amd64 Yosys 0.52-2 packages for make synth xc7."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import tempfile
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
PACKAGES = json.loads((ROOT / "packages.json").read_text("utf-8"))
CACHE = ROOT / ".runs/packages"


def check(data, spec):
    if len(data) != spec["bytes"] or sha256(data).hexdigest() != spec["sha256"]:
        raise ValueError("Bad package size or hash: " + spec["file"])


def download(spec):
    size, step = spec["bytes"], 524288

    def piece(start):
        stop = min(start + step, size)
        for base in ("https://deb.debian.org/debian/", "https://mirrors.tuna.tsinghua.edu.cn/debian/",
                     "https://ftp.debian.org/debian/", "https://snapshot.debian.org/archive/debian/20261123T000000Z/"):
            req = Request(base+spec["file"], headers={"Range": f"bytes={start}-{stop-1}"})
            try:
                with urlopen(req, timeout=45) as response:
                    n = size if response.status == 200 else stop - start
                    data = response.read(n+1)
                    if len(data) == n:
                        return data[start:stop] if response.status == 200 else data
            except OSError:
                continue
        raise OSError("Could not retrieve " + spec["file"] + f" at byte {start}")

    with ThreadPoolExecutor(6) as pool:
        data = b"".join(pool.map(piece, range(0, size, step)))
    check(data, spec)
    return data


def prepare(cache=CACHE):
    cache.mkdir(exist_ok=True, parents=True)
    for name, spec in PACKAGES.items():
        f = cache / (name + ".deb")
        if not f.exists():
            print("Downloading", spec["file"], flush=True)
            with tempfile.TemporaryDirectory(dir=cache) as folder:
                tmp = Path(folder) / f.name
                tmp.write_bytes(download(spec))
                tmp.replace(f)
        check(f.read_bytes(), spec)
        print("Verified", name, spec["sha256"])


def extract(work, env, log):
    """Load the two executables privately. No apt install or shared library replacement."""
    for name, spec in PACKAGES.items():
        path = CACHE / (name + ".deb")
        if not path.is_file():
            raise FileNotFoundError("Run python labs/apbtimer/extras.py before --all")
        data = path.read_bytes()
        check(data, spec)
        print("DEB", name, spec["sha256"], file=log, flush=True)
        subprocess.run(["dpkg-deb", "-x", "-", "trixie"], env=env, cwd=work, input=data,
                       check=True, timeout=90, stdout=log, stderr=subprocess.STDOUT)
    root = work / "trixie/usr"
    lib = root / "lib/x86_64-linux-gnu"
    # When the ELF loader is run explicitly, Yosys searches for ABC and
    # technology libraries relative to the loader's own location.
    (root / "lib/share").mkdir(exist_ok=True)
    (root / "lib/share/yosys").symlink_to(root / "share/yosys", target_is_directory=True)
    env.update(YROOT=str(root), YLIB=str(lib))
    for name, target in (("yosys", work / "bin"), ("yosys-abc", lib)):
        wrapper = target / name
        wrapper.write_text('#!/bin/sh\nexec "$YLIB/ld-linux-x86-64.so.2" --library-path "$YLIB" '
                           f'"$YROOT/bin/{name}" "$@"\n')
        wrapper.chmod(0o755)


if __name__ == "__main__":
    prepare()
