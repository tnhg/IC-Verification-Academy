"""Preserve original per-simulation coverage databases and verify their extracted rows."""
from hashlib import sha256
import io
from pathlib import Path
import tarfile

from suite import COVER, check


def pack_dbs(files, output):
    with tarfile.open(output,"w:xz",preset=4) as tar:
        for key in sorted(files):
            data = files[key].read_bytes()
            info = tarfile.TarInfo(key)
            info.size = len(data)
            tar.addfile(info,io.BytesIO(data))


def verify_dbs(z, path):
    names = {n[:-7] for n in z.namelist() if n.endswith("coverage.dat.sha256")}
    check(len(names)==27,"Database inventory")
    with tarfile.open(path,"r|xz") as tar:
        for info in tar:
            key = info.name
            check(key in names and info.isfile() and 0<info.size<8000000,"Bad database record")
            names.remove(key)
            data = tar.extractfile(info).read()
            digest = sha256(data).hexdigest().encode()+b"\n"
            check(z.read(key+".sha256")==digest,"Database differs: "+key)
            lines = b"".join(line+b"\n" for line in data.split(b"\n") if COVER in line)
            check(lines==z.read(key+".bins"),"Changed bin rows "+key)
    check(not names,"Missing databases")
