"""Simulation entry point. Usage: python run.py"""

import os
from pathlib import Path

from cocotb_tools.runner import get_runner

ROOT = Path(__file__).resolve().parent.parent

os.environ["PYTHONPATH"] = os.pathsep.join(
    [str(ROOT / "tb"), str(ROOT / "model"), os.environ.get("PYTHONPATH", "")]
)

runner = get_runner("icarus")
runner.build(
    verilog_sources=[ROOT / "rtl" / "cordic.sv"],
    hdl_toplevel="cordic",
    build_args=["-g2012"],
    defines={},
    build_dir=ROOT / "tb" / "sim_build",
)
runner.test(hdl_toplevel="cordic", test_module="test_cordic")
