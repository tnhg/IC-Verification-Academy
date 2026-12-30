"""Run the upstream SPI tests, an independent CS check and the four-mode sweep."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
env = os.environ.copy()
env.setdefault("PROCESSOR_ARCHITECTURE", "AMD64")
CS_TOP = "SPI_Master_With_Single_CS_TB"
SIGNALS = ("r_Rst_L", "r_Clk", "w_SPI_Clk", "w_SPI_CS_n", "w_SPI_MOSI",
           "w_Master_RX_DV", "w_Master_RX_Byte")


def read_pins(path):
    """Read only the seven top-level ports/signals of these XSim VCDs."""
    ids, changes = {}, {key: [] for key in SIGNALS}
    depth, tick = 0, 0
    text = path.read_text(encoding="ascii")
    if not re.search(r"\$timescale\s+1ps\s+\$end", text):
        raise ValueError("Expected a 1 ps XSim VCD")
    for line in text.splitlines():
        if line.startswith("$scope "):
            depth += 1
        elif line.startswith("$upscope "):
            depth -= 1
        elif depth == 1 and line.startswith("$var "):
            code, name = line.split()[3:5]
            if name in changes:
                ids[code] = name
        elif line.startswith("#"):
            tick = int(line[1:])
        elif line and line[0] in "01xzb":
            if line[0] == "b":
                value, code = line[1:].split()
            else:
                value, code = line[0], line[1:]
            if code in ids:
                history = changes[ids[code]]
                if not history or history[-1][1] != value:
                    history.append((tick, value))
    for name, history in changes.items():
        if not history or history[0][0] != 0:
            raise ValueError(f"Missing initial value for {name}")
    return changes


def check_cs(changes, language):
    """Independently reconstruct the two mode-3 bytes from the pin traces."""
    def require(ok, message):
        if not ok:
            raise ValueError(f"{language} CS probe: {message}")

    def sample(name, tick):
        return next(v for t, v in reversed(changes[name]) if t <= tick)

    reset = changes["r_Rst_L"]
    require([v for _, v in reset] == ["0", "1"], "expected reset then release")
    start = reset[-1][0]

    def transitions(name, idle):
        require(sample(name, start) == idle, f"{name} not idle after reset")
        return [(t, v) for t, v in changes[name] if t > start]

    cs = transitions("w_SPI_CS_n", "1")
    require([v for _, v in cs] == ["0", "1"], f"expected one low CS_n window, got {cs}")
    begin, end = cs[0][0], cs[1][0]
    sclk = transitions("w_SPI_Clk", "1")
    require([v for _, v in sclk] == ["0", "1"] * 16, "expected 32 SCLK transitions")
    require(all(begin < t < end for t, _ in sclk), "SCLK outside active CS_n")
    require(all(a[0] < b[0] for a, b in zip(sclk, sclk[1:])), "zero-width SCLK pulse")
    # Mode 3 samples MOSI on each rising SCLK edge. Check the entire wire word
    # independently of the loopback byte comparison in the upstream benches.
    samples = [t for t, level in sclk if level == "1"]
    bits = "".join(sample("w_SPI_MOSI", t - 1) for t in samples)
    require(bits == f"{0xC1:08b}{0xC2:08b}", f"MOSI mismatch: {bits}")

    dv = transitions("w_Master_RX_DV", "0")
    require([v for _, v in dv] == ["1", "0"] * 2, f"expected two RX_DV pulses, got {dv}")
    clocks = [t for t, value in changes["r_Clk"] if value == "1" and t > start]
    require(clocks and clocks[-1] > end, "trace ended before idle could be checked")
    for i, expected in enumerate((0xC1, 0xC2)):
        high, low = dv[2*i][0], dv[2*i+1][0]
        require(high == samples[8*i+7] and low <= end, "RX_DV outside byte boundary")
        require((high, low) in zip(clocks, clocks[1:]), "RX_DV width is not one system clock")
        require(sample("w_Master_RX_Byte", high) == f"{expected:08b}",
                f"wrong RX byte at {high} ps")
    print(f"CS_PROBE {language} PASS mode=3 CS_n=1->0->1 low_ps=[{begin},{end}) "
          f"SCLK_edges={len(sclk)} MOSI=C1,C2 RX_DV=2x1clk RX=C1,C2 final_CS_n=1", flush=True)


def invoke(cwd, tool, *args, intentional=False):
    command = [shutil.which(tool) or tool, *map(str, args)]
    result = subprocess.run(command, cwd=cwd, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=120)
    text = result.stdout.decode("utf-8", "replace")
    print(text.replace("\r\n", "\n"), flush=True)
    if intentional:
        if not re.search(r"Fatal: mode [0-3] bit 0 mismatch tx=01\b", text, re.I):
            raise RuntimeError("Expected bit-order failure was not observed.")
        print("DETECTED intentional fault | reversed check, byte 01 bit 0")
        return text
    if result.returncode or re.search(r"(?im)^(ERROR|Fatal|FATAL_ERROR|WARNING):", text):
        raise RuntimeError(f"{tool} failed. See transcript.")
    return text


def spi(fault=False):
    base = ROOT / "spi"
    src = base / "Verilog" / "source"
    sim = base / "Verilog" / "sim"
    master = src / "SPI_Master.v"
    tests = [
        ("SPI_Master_TB", [master, sim / "SPI_Master_TB.sv"], ["c1", "be", "ef"]),
        ("SPI_Master_With_Single_CS_TB", [src / "SPI_Master_With_Single_CS.v",
                                          sim / "SPI_Master_With_Single_CS_TB.sv"], ["c1", "c2"]),
        ("mode_sweep", [master, base / "mode_sweep.sv"], []),
    ]
    for top, files, expect in tests:
        if fault and expect:
            continue
        with tempfile.TemporaryDirectory(dir=ROOT, prefix=".spi-") as tmp:
            if fault:
                copy = Path(tmp) / 'reversed.sv'
                copy.write_text(files[1].read_text().replace('tx[7-samples]', 'tx[samples]'))
                files[1] = copy
            invoke(tmp, "xvlog", "-sv", "-i", src, *files)
            debug = ["-debug", "typical"] if top == CS_TOP else []
            invoke(tmp, "xelab", "-timescale", "1ns/1ps", "-s", "snapshot", top, *debug)
            result = invoke(tmp, "xsim", "snapshot", "-runall", intentional=fault)
            if fault:
                return
            if "$finish" not in result:
                raise RuntimeError("Simulation did not finish")
            if top == CS_TOP:
                # This SV bench already calls $dumpfile and $dumpvars.
                check_cs(read_pins(Path(tmp) / "dump.vcd"), "Verilog")
            if expect:
                pairs = re.findall(r"sent out 0x(\w+), received 0x(\w+)", result.lower())
                if pairs != [(s, s) for s in expect]:
                    raise RuntimeError(f"{top} sent/received mismatch: {pairs}")
            elif ("SWEEP PASS 1024" not in result or
                  sorted(re.findall(r"MODE (\d) PASS bytes=256", result)) != list("0123")):
                raise RuntimeError("Incomplete mode sweep")
    vhdl = base / "VHDL"
    for top, _, expect in tests[:2]:
        with tempfile.TemporaryDirectory(dir=ROOT, prefix=".spi-vhdl-") as tmp:
            # Upstream uses "severity failure" as the unconditional simulator stop.
            # Preserve the stimulus, replace just the termination in the scratch copy.
            original = (vhdl / "sim" / (top+".vhd")).read_text()
            marker = 'assert false report "Test Complete" severity failure;'
            if original.count(marker) != 1:
                raise ValueError("VHDL termination changed")
            tb = Path(tmp)/(top+".vhd")
            tb.write_text(original.replace(marker,'report "Test Complete"; std.env.finish;'))
            print("VHDL 2008 | adapted unconditional termination:", top, flush=True)
            invoke(tmp, "xvhdl", "--2008", vhdl/"source"/"SPI_Master.vhd",
                   vhdl/"source"/"SPI_Master_With_Single_CS.vhd", tb)
            if top == CS_TOP:
                invoke(tmp, "xelab", "-s", "snapshot", top, "-debug", "typical")
                script = Path(tmp) / "probe.tcl"
                script.write_text("open_vcd dump.vcd\n" +
                                  "".join(f"log_vcd [get_objects /{top}/{pin}]\n" for pin in SIGNALS) +
                                  "run all\nclose_vcd\nexit\n", encoding="ascii")
                result = invoke(tmp, "xsim", "snapshot", "-onfinish", "stop", "-tclbatch", script.name)
                check_cs(read_pins(Path(tmp) / "dump.vcd"), "VHDL")
            else:
                invoke(tmp, "xelab", "-s", "snapshot", top)
                result = invoke(tmp, "xsim", "snapshot", "-runall")
            pairs = re.findall(r"sent out 0x(\w+), received 0x(\w+)", result.lower())
            if pairs != [(s, s) for s in expect] or "Test Complete" not in result:
                raise RuntimeError(f"{top} VHDL sent/received mismatch: {pairs}")
    print("PASS spi 5/5 suites (10 upstream bytes + 1024 additional frames)")


if __name__ == "__main__":
    if sys.argv[1:] not in (["spi"], ["spi", "--fault"]):
        raise SystemExit("Usage: python labs/sv/check.py spi [--fault]")
    spi("--fault" in sys.argv)

