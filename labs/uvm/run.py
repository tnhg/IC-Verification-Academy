"""Run one complete, offline UVM lab in a clean XSim build directory."""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
SOURCES = {
    "spi": "-i . TB/clk_rst/osc_model.sv TB/clk_rst/clk_rst_if.sv TB/clk_rst/clk_rst_pkg.svh "
           "TB/irq/irq_if.sv TB/irq/irq_pkg.svh TB/gpio/gpio_if.sv TB/gpio/gpio_pkg.svh "
           "TB/spi/spi_if.sv TB/spi/spi_pkg.svh TB/tests/tests_pkg.svh TB/tb_top.sv",
    "alu": "-i tb tb/alu_pkg.svh rtl/alu.sv tb/alu_if.sv tb/alu_tb_top.sv",
    "bridge": "-i tb/if -i tb/tests -i tb/env -i tb/agents -i tb/seq_items "
              "rtl/axi_to_apb_bridge.v tb/top/tb_top.sv",
    "async": "-i tb/uvm rtl/sync_2ff.sv rtl/async_fifo.sv tb/uvm/fifo_if.sv "
             "tb/uvm/fifo_pkg.sv tb/uvm/fifo_sva.sv tb/uvm/tb_top.sv tb/directed/tb_fifo_directed.sv",
}
CASES = {
    "spi": [(name, "") for name in ("base_test", "basic_test", "gpio_in_test",
                                      "gpio_out_test", "gpio_out_RAL_test")],
    "alu": [("add_test", ""), ("random_test", "")],
    "bridge": [("axi_to_apb_base_test", "UVM_VERBOSITY=UVM_HIGH")],
    "async": [("fifo_random_test", "WCLK_PERIOD=10 RCLK_PERIOD=17"),
              ("fifo_full_test", "WCLK_PERIOD=10 RCLK_PERIOD=17"),
              ("fifo_empty_test", "WCLK_PERIOD=17 RCLK_PERIOD=10")],
}
# These mutations are applied only to the disposable build copy. Each has one
# predicted failure signature, so a compile error cannot count as detection.
FAULTS = {
    "spi": ("RTL/spi_gpio_top.vhdl", "gpio_out <= gpio_out_s;", "gpio_out <= not gpio_out_s;",
            "PROBE_FAIL output pins differ from SPI writes"),
    "alu": ("rtl/alu.sv", "bus.cmd.a + bus.cmd.b", "bus.cmd.a - bus.cmd.b",
            "PROBE_FAIL expected"),
    "bridge": ("rtl/axi_to_apb_bridge.v", "s_axi_rresp  <= m_apb_pslverr ? RESP_SLVERR : RESP_OKAY;",
               "s_axi_rresp  <= RESP_OKAY;", "PROBE_FAIL response mapping"),
    "async": ("rtl/async_fifo.sv", "assign rdata = mem[rbin[ASIZE-1:0]];",
              "assign rdata = mem[rbin[ASIZE-1:0]] ^ 8'h01;", "[SB] MISMATCH expected="),
}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def counts(log, pattern):
    matches = list(re.finditer(pattern, log, re.M))
    require(len(matches) == 1, "Expected exactly one match for " + pattern)
    return tuple(map(int, matches[0].groups()))


def validate(project, name, log):
    require("$finish called at time" in log, "Did not reach $finish")
    if name == "tb_fifo_directed":
        accepted, = counts(log, r"writes accepted\s*: (\d+)")
        reads, = counts(log, r"reads checked\s*: (\d+)")
        require(accepted == reads > 16 and "RESULT: PASS" in log and
                counts(log, r"errors\s*: (\d+)") == (0,), "Directed test failed")
        return f"writes = reads = {reads}"
    require(f"Running test {name}..." in log and "--- UVM Report Summary ---" in log,
            "Wrong test or missing UVM summary")
    for severity in ("WARNING", "ERROR", "FATAL"):
        require(counts(log, rf"^UVM_{severity} *: *(\d+)") == (0,), severity)
    if project == "spi":
        n, reads, writes, masked, enabled, clears, pending = counts(
            log, r"SPI_CHECK n=(\d+) reads=(\d+) writes=(\d+) masked=(\d+) "
                 r"enabled=(\d+) clears=(\d+) pending=(\d+)")
        require(not pending and n == reads + writes and n == log.count("SPI transaction collected"),
                "Incomplete SPI frame or missing monitor transaction")
        if name == "base_test":
            require(n == 0, "Unexpected traffic during build smoke test")
            return "smoke only, no bus stimulus"
        if name == "basic_test":
            require(n == 7 and enabled >= 1 and clears == 1 and
                    "*** TEST PASSED, vectors: 2, pass: 2" in log, "SPI interrupt or read-clear")
        elif name == "gpio_in_test":
            require(n == 14 and reads == 13 and masked == 3 and enabled == 10, "GPIO input mask")
        else:
            require(reads == writes == 100 and "*** TEST PASSED, vectors: 100, pass: 100" in log,
                    "SPI write/read pairs")
        return f"{n} frames, {reads} reads, {writes} writes, {clears} IRQ clears"
    if project == "alu":
        n, add, bit_and, xor, mul, pending = counts(
            log, r"ALU_CHECK n=(\d+) add=(\d+) and=(\d+) xor=(\d+) mul=(\d+) pending=(\d+)")
        require("Test PASS: 10000/10000" in log and not pending and
                n == 10000 == add + bit_and + xor + mul, "ALU command count")
        require((add == n if name == "add_test" else min(add, bit_and, xor, mul) > 0),
                "Operation mix")
        return f"verified {n} values and latencies"
    if project == "bridge":
        n, writes, errors, waits, pending = counts(
            log, r"BRIDGE_CHECK n=(\d+) writes=(\d+) err=(\d+) waits=(\d+) pending=(\d+)")
        require("UVM TESTBENCH PASSED CLEANLY" in log and
                counts(log, r"TOTAL TRANSACTIONS VERIFIED : (\d+)") == (34,) and
                counts(log, r"TOTAL VERIFICATION FAILURES : (\d+)") == (0,) and
                len(re.findall(r"\[SCB_MATCH\] (?:WRITE|READ) PASS:", log)) == 34
                and n == 34 and pending == 0,
                "Expected 34 completed bridge transactions")
        require(0 < writes < n and 0 < errors < n and waits > 0, "Missing bridge scenario")
        return f"{n} verified, {errors} injected errors mapped, {waits} wait cycles"
    accepted, blocked = counts(log, r"writes accepted=(\d+) dropped\(full\)=(\d+)")
    reads, ignored = counts(log, r"reads accepted=(\d+) ignored\(empty\)=(\d+)")
    match, mismatch, peak = counts(log, r"matches=(\d+) mismatches=(\d+) peak_occupancy\(model\)=(\d+)")
    fill, full_hits, drain, empty_hits = counts(
        log, r"FIFO_CHECK fill=(\d+) blocked=(\d+) drain=(\d+) ignored=(\d+)")
    require(f"{name} : PASSED" in log and accepted + blocked == 500 and
            accepted == reads == match > 0 and mismatch == 0 and 0 < peak <= 16,
            "FIFO transaction accounting")
    require(full_hits == blocked and empty_hits == ignored and drain > 0 and
            (name != "fifo_full_test" or (fill > 0 and blocked > 0)) and
            (name != "fifo_empty_test" or ignored > 0), "FIFO event coverage")
    return f"{reads} matched, {blocked} blocked writes, {ignored} ignored reads"


def run(project, work, out, fault=False):
    env = os.environ.copy()
    if os.name == "nt":
        env.setdefault("PROCESSOR_ARCHITECTURE", "AMD64")

    def command(tool, *args):
        path = shutil.which(tool)
        if not path:
            raise RuntimeError("Vivado 2023.2 bin missing on PATH: " + tool)
        print("\n$ " + " ".join([tool, *args]), file=out, flush=True)
        result = subprocess.run([path, *args], cwd=work, env=env, timeout=180,
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        log = result.stdout.decode("utf-8", errors="backslashreplace").replace("\r\n", "\n")
        print(log, file=out, flush=True)
        require(not result.returncode, f"{tool} exited {result.returncode}")
        require(not re.search(r"^(?:ERROR|FATAL|CRITICAL WARNING):|PROBE_FAIL|SVA:|RESULT: FAIL",
                              log, re.I | re.M), f"{tool} emitted failures")
        for line in log.splitlines():
            if line.startswith("WARNING:"):
                require(("[XSIM 43-4468]" in line and "xlnx_uvm_package.sv" in line)
                        or ("[XSIM 43-4127]" in line and "fifo_sva.sv" in line),
                        "Unreviewed warning " + line)
        return log

    def test(name, snapshot, extra=""):
        args = ["-sv_seed", "1", "-runall"]
        if snapshot == "uvm_lab":
            plus = [f"UVM_TESTNAME={name}", *extra.split()]
            contents = "".join("-testplusarg " + x + "\n" for x in plus)
            # Windows .bat splits unquoted '='. Pass the switches in a file.
            (work / "plus.args").write_text(contents, encoding="ascii")
            print("\nplus.args\n" + contents, file=out)
            args.extend(["-f", "plus.args"])
        log = command("xsim", snapshot, *args)
        msg = f"PASS {name} | {validate(project, name, log)}"
        print(msg, file=out, flush=True)
        print(msg, flush=True)

    root = ROOT / project
    print(f"project={project} commit={root.joinpath('commit').read_text().strip()}", file=out)
    for directory in (["RTL", "TB"] if project == "spi" else ["rtl", "tb"]):
        shutil.copytree(root / directory, work / directory)
    if fault:
        path, original, mutation, _ = FAULTS[project]
        src = work / path
        text = src.read_text(encoding="utf-8")
        require(text.count(original) == 1, "Mutation site changed")
        src.write_text(text.replace(original, mutation), encoding="utf-8")
        print(f"NEGATIVE CONTROL {path}: {original} -> {mutation}", file=out)
    shutil.copyfile(ROOT / "checks" / f"{project}.sv", work / "lab_probe.sv")
    for src in sorted(work.rglob("*")):
        if src.is_file():
            print(hashlib.sha256(src.read_bytes()).hexdigest(), src.relative_to(work).as_posix(), file=out)
    if project == "spi":
        command("xvhdl", "RTL/spi_gpio_pkg.vhdl", "RTL/spi.vhdl", "RTL/synchronizer.vhdl",
                "RTL/spi_gpio_top.vhdl")
    command("xvlog", "-sv", "-L", "uvm", *SOURCES[project].split(), "lab_probe.sv")
    top = "alu_tb_top" if project == "alu" else "tb_top"
    command("xelab", "-timescale", "1ns/1ps", "-L", "uvm", top, "lab_probe",
            "-s", "uvm_lab", "--debug", "off", "-mt", "4")
    for name, extra in CASES[project]:
        test(name, "uvm_lab", extra)
    if project == "async":
        command("xelab", "-timescale", "1ns/1ps", "tb_fifo_directed", "-s", "directed", "-mt", "4")
        test("tb_fifo_directed", "directed")
    print("PASS ALL", file=out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", choices=SOURCES)
    parser.add_argument("--fault", action="store_true", help="Run a disposable fault-injection experiment")
    args = parser.parse_args()
    build = ROOT / ".build"
    build.mkdir(exist_ok=True)
    logfile = build / (args.project + (".fault.log" if args.fault else ".log"))
    print(f"Console log: {logfile}", flush=True)
    with tempfile.TemporaryDirectory(dir=build, prefix=args.project + "-") as workdir:
        with logfile.open("w", encoding="utf-8", newline="\n") as out:
            try:
                run(args.project, Path(workdir), out, args.fault)
            except ValueError:
                out.flush()
                marker = FAULTS[args.project][3]
                if not args.fault or marker not in logfile.read_text(encoding="utf-8"):
                    raise
                print(f"DETECTED intentional fault | {marker}", file=out)
                print(f"DETECTED intentional fault | {marker}")
            else:
                require(not args.fault, "Fault was not detected")
