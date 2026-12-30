"""Stress the MyHDL/VVP shutdown path on both original and strengthened mux stimuli."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import os
from run import ROOT, copy_verified, environment, run_checked, strengthen_wishbone_mux


def stress():
    runs = ROOT / ".runs"
    runs.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=runs, prefix="stress-") as temp, (runs / "stress.log").open("w") as log:
        work = Path(temp)
        copy_verified("wishbone", work)
        tb = work / "tb"
        shutil.copyfile(ROOT / "myhdl_entry.py", tb / "myhdl_entry.py")
        for i in range(50):
            if i == 25:
                strengthen_wishbone_mux(tb, log)
            expected = "11 22 33 44" if i < 25 else "a5 5a c3 3c"
            out = run_checked(["python3", "-B", "myhdl_entry.py", "test_wb_mux_2"],
                              tb, environment(work), log)
            if out.count("VVP clean exit 0") != 1 or f"[master] Read data a:0x00010004 d:{expected}" not in out:
                raise RuntimeError(f"Bad mux response or VVP exit at run {i + 1}")
            for suffix in ("lxt", "vvp"):
                path = tb / ("test_wb_mux_2." + suffix)
                if not path.stat().st_size:
                    raise RuntimeError(f"Empty {suffix} at run {i + 1}")
                print(f"{path.name}: {path.stat().st_size} bytes", file=log)
                path.unlink()
            print(f"PASS iteration {i + 1}", file=log, flush=True)
        summary = "PASS Wishbone MUX 50/50 | 25 original + 25 strengthened | clean VVP and non-empty traces"
        print(summary, file=log)
        print(summary)


if __name__ == "__main__":
    if os.name == "nt":
        sys.exit(subprocess.call(["wsl.exe", "-d", "Ubuntu-20.04", "-e", "/usr/bin/python3", "stress.py"], cwd=ROOT))
    stress()
