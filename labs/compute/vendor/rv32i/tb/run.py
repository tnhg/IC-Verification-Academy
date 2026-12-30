"""Simulation entry point. Usage: python run.py"""

import os
import sys
from pathlib import Path

from cocotb_tools.runner import get_runner

ROOT = Path(__file__).resolve().parent.parent
RTL = ROOT / "rtl"

os.environ["PYTHONPATH"] = os.pathsep.join(
    [str(ROOT / "tb"), str(ROOT / "model"), os.environ.get("PYTHONPATH", "")]
)

# the ROM image only matters for synthesis - the TB backdoor-loads every
# program - but $readmemh still needs a real file to keep icarus quiet
sys.path.insert(0, str(ROOT / "model"))
from asm import fibonacci  # noqa: E402

mem = ROOT / "rtl" / "program.mem"
if not mem.exists():
    mem.write_text("\n".join(f"{w:08x}" for w in fibonacci(10)) + "\n")

runner = get_runner("icarus")
runner.build(
    verilog_sources=[RTL / "rv32i_core.sv", RTL / "rv32i_soc.sv"],
    hdl_toplevel="rv32i_soc",
    build_args=["-g2012"],
    defines={"PROGRAM_FILE": mem.as_posix()},
    build_dir=ROOT / "tb" / "sim_build",
)
runner.test(hdl_toplevel="rv32i_soc", test_module="test_core")
