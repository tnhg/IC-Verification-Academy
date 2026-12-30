"""Optional private packages for the upstream lint and synthesis targets."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import subprocess
from urllib.request import Request, urlopen
from zipfile import ZipFile

CACHE = Path(__file__).resolve().parent / ".runs/packages"
# The two .deb hashes come from Ubuntu focal's package index, the wheel
# hash from PyPI's JSON metadata. Never install these packages system-wide.
PACKAGES = {
    "verilator.whl": (
        "https://files.pythonhosted.org/packages/4f/46/b5b817e9652f8179cef831b37a150866e9cbbb5bcad3d5d6fe86281bd3fd/"
        "verilator-5.54.0-py3-none-manylinux_2_17_x86_64.manylinux2014_x86_64.whl",
        "10b031668dd82c879c1bed9848d8e46ef836b7410a091faec0692edb7461d693", 7283936),
    "yosys_0.9-1build2_amd64.deb": (
        "https://archive.ubuntu.com/ubuntu/pool/universe/y/yosys/yosys_0.9-1build2_amd64.deb",
        "373c008aa853b60c9bbbf1a876908d79e12b48d5ab57fe86816a2bbe2a9a1830", 2130844),
    "libtcl8.6_8.6.10+dfsg-1_amd64.deb": (
        "https://archive.ubuntu.com/ubuntu/pool/main/t/tcl8.6/libtcl8.6_8.6.10+dfsg-1_amd64.deb",
        "390780dbbccaad89676577ebe681e588ee170637a6f272e6f74fcb041f90785f", 902372),
}


def download_piece(url, first, end):
    req = Request(url, headers={"Range": f"bytes={first}-{end - 1}"})
    for attempt in range(3):
        try:
            with urlopen(req, timeout=75) as response:
                data = response.read(end - first + 1)
            if len(data) != end - first:
                raise OSError("Incomplete or unsupported byte range")
            return data
        except OSError:
            if attempt == 2:
                raise


def fetch():
    CACHE.mkdir(exist_ok=True, parents=True)
    for name, (url, digest, size) in PACKAGES.items():
        dst = CACHE / name
        if not dst.exists() or sha256(dst.read_bytes()).hexdigest() != digest:
            print("Fetching", name, flush=True)
            if name.endswith(".whl"):
                with ThreadPoolExecutor(max_workers=5) as worker:
                    pieces = [worker.submit(download_piece, url, i, min(size, i+524288))
                              for i in range(0, size, 524288)]
                data = b"".join(p.result() for p in pieces)
            else:
                with urlopen(url, timeout=180) as response:
                    data = response.read(size + 1)
            if len(data) != size or sha256(data).hexdigest() != digest:
                raise ValueError("Bad package " + name)
            dst.write_bytes(data)
        print("Verified", name)


def extract(work, env, log):
    """Unpack just the auxiliary tools inside the disposable run directory."""
    root = work / "tools"
    for name, (_, digest, size) in PACKAGES.items():
        path = CACHE / name
        if not path.is_file():
            raise FileNotFoundError("Run python labs/axigpio/extras.py before --all")
        if path.stat().st_size != size or sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError("Wrong package " + name)
        print(f"VERIFIED {name} sha256={digest}", file=log)
        if name.endswith(".deb"):
            subprocess.run(["dpkg-deb", "-x", path, root], cwd=work, env=env,
                           check=True, timeout=60, stdout=log, stderr=log)
        else:
            with ZipFile(path) as wheel:
                # lint-only needs the executable and these two standard headers
                for entry in ("include/verilated_std.sv", "include/verilated_std_waiver.vlt"):
                    wheel.extract("verilator/" + entry, root)
                exe = work / "bin/verilator"
                exe.write_bytes(wheel.read("verilator/bin/verilator_bin"))
                exe.chmod(0o755)
    env["LD_LIBRARY_PATH"] += f":{root}/usr/lib/x86_64-linux-gnu"
    env["VERILATOR_ROOT"] = str(root / "verilator")
    env["PATH"] = f"{root}/usr/bin:" + env["PATH"]


if __name__ == "__main__":
    fetch()
