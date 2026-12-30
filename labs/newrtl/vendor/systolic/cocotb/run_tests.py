"""Builds and runs the cocotb suite against systolic_array.v on Icarus
Verilog.

Usage: python run_tests.py
"""
from pathlib import Path

from cocotb_tools.runner import get_runner


def main():
    cocotb_dir = Path(__file__).resolve().parent
    rtl_dir = cocotb_dir.parent / "rtl"

    sources = [
        rtl_dir / "pe.v",
        rtl_dir / "pe_array.v",
        rtl_dir / "systolic_array.v",
    ]

    runner = get_runner("icarus")
    runner.build(
        verilog_sources=sources,
        hdl_toplevel="systolic_array",
        build_dir=str(cocotb_dir / "sim_build"),
    )
    runner.test(
        test_module="test_systolic_array",
        hdl_toplevel="systolic_array",
        test_dir=str(cocotb_dir),
        build_dir=str(cocotb_dir / "sim_build"),
        results_xml="results.xml",
    )


if __name__ == "__main__":
    main()
