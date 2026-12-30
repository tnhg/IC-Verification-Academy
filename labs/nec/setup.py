"""Fetch and verify only the seven Linux Python wheels for this RTL exercise."""
import json
from pathlib import Path
import subprocess
import os
import tempfile
from model import check,sha

ROOT=Path(__file__).resolve().parent
CACHE=ROOT/".cache"


def wheels(download=False):
    data=(ROOT/"wheels.json").read_bytes()
    check(sha(data)=="92924495ecd4146cce407434b5d9f476b1b4e6c9d93e49ff3a77d9dc98ba06f6","Wheel list")
    check(sha((ROOT/"requirements.txt").read_bytes())=="8cd5c745f20b5d98477e659f6f97656a0c4eedd090b932f0bb2b5de4a0249d4c","Wheel pins")
    pins=json.loads(data)
    for name,info in pins.items():
        target=CACHE/name
        if download and not target.exists():
            CACHE.mkdir(exist_ok=True)
            with tempfile.TemporaryDirectory(dir=CACHE) as temp:
                dest=Path(temp)/name
                curl="curl.exe" if os.name=="nt" else "curl"
                print("Fetching",name,flush=True)
                subprocess.run([curl,"--proto","=https","--retry","2","--max-time","120",
                                "-fsSL",info["url"],"-o",str(dest)],check=True)
                check(sha(dest.read_bytes())==info["sha256"],"Wheel mismatch "+name)
                dest.replace(target)
        check(target.is_file() and sha(target.read_bytes())==info["sha256"],
              "Missing or modified wheel. Run python labs/nec/setup.py after checking "+name)
    return pins


if __name__=="__main__":
    print("Verified",len(wheels(True)),"NEC wheels. No system packages modified.")

