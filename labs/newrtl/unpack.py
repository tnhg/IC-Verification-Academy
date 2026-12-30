"""Extract a previously SHA-256 verified .conda package with Ubuntu's libzstd."""
from ctypes import CDLL, c_char_p, c_size_t, c_ulonglong, create_string_buffer
from pathlib import Path
import subprocess
import sys
import zipfile


def decompress(blob):
    lib = CDLL("libzstd.so.1")
    lib.ZSTD_getFrameContentSize.argtypes = (c_char_p, c_size_t)
    lib.ZSTD_getFrameContentSize.restype = c_ulonglong
    lib.ZSTD_decompress.argtypes = (c_char_p, c_size_t, c_char_p, c_size_t)
    lib.ZSTD_decompress.restype = c_size_t
    size = lib.ZSTD_getFrameContentSize(blob, len(blob))
    if size > 64 * 1024**2:
        raise ValueError("Bad size in pinned package")
    buf = create_string_buffer(size)
    if lib.ZSTD_decompress(buf, size, blob, len(blob)) != size:
        raise ValueError("Bad zstd payload")
    return buf.raw


if __name__ == "__main__":
    target = Path(".runtime/icarus")
    target.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(sys.argv[1]) as archive:
        pkg, = [name for name in archive.namelist() if name.startswith("pkg-") and name.endswith(".tar.zst")]
        subprocess.run(["tar", "--no-same-owner", "-x", "-C", str(target)],
                       input=decompress(archive.read(pkg)), check=True)
