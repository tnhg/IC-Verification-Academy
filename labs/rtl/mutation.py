"""Demonstrate why an empty receive queue does not prove correct data."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from run import ROOT, cocotb, copy_verified, environment


def demonstrate():
    runs = ROOT / ".runs"
    runs.mkdir(exist_ok=True)
    logfile = runs / "mutation.log"
    with tempfile.TemporaryDirectory(dir=runs, prefix="mutation-") as build, logfile.open("w") as log:
        work = Path(build)
        copy_verified("uart", work)
        path = work / "rtl/uart_rx.v"
        original = "m_axis_tdata_reg <= data_reg;"
        modified = "m_axis_tdata_reg <= data_reg ^ 8'h01;"
        source = path.read_text()
        if source.count(original) != 1:
            raise RuntimeError("Expected one UART assignment")
        path.write_text(source.replace(original, modified))
        print(f"Intentional mutation in temporary copy: {original} -> {modified}", file=log)
        try:
            cocotb("uart", work, environment(work), log)
        except RuntimeError as exc:
            # An infrastructure error must never count as catching a real defect.
            if str(exc) != "UART payload mismatch #1: got 01, expected 00":
                raise
            print(f"DETECTED: {exc}", file=log)
            print(f"DETECTED: {exc}\nOriginal sources unchanged. Full log: {logfile}")
            return
        raise RuntimeError("The intentionally corrupt UART escaped detection")


if __name__ == "__main__":
    if os.name == "nt":
        sys.exit(subprocess.call(["wsl.exe", "-d", "Ubuntu-20.04", "-e",
                                  "/usr/bin/python3", "mutation.py"], cwd=ROOT))
    demonstrate()
