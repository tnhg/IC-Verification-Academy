"""Offline consistency checks. Recheck provenance, exact source bytes and PASS evidence."""
from hashlib import sha256
import json
import re
from run import CASES, FAULTS, ROOT, SOURCES, require, validate


def verify_spi_irq(log, commit):
    rows = re.findall(r"^IRQ_BITMAP before=(\w+) after=(\w+) input_en=(\w+) int_en=(\w+) "
                      r"expected=(\w+) actual=(\w+)$", log, re.M)
    require(len(rows) == 1, "Expected one IRQ bitmap comparison")
    before, after, inputs, enable, expected, actual = (int(v, 16) for v in rows[0])
    require((before ^ after) & inputs & enable == expected == actual != 0,
            "GPIO change, enabled IRQ bits and SPI readback disagree")
    arm = f"SPI_TRACE frame=6 read=0 addr=5 value={enable:02x}"
    require(arm in log and f"SPI_TRACE frame=2 read=0 addr=4 value={inputs:02x}" in log and
            f"SPI_TRACE frame=5 read=1 addr=1 value={before:02x}" in log,
            "IRQ preconditions differ from the bus trace")
    window = log.split(arm)[1].split("IRQ_BITMAP")[0]
    require(re.findall(r"Got transaction: gpio_in=0x([0-9a-fA-F]+)", window) == [f"{after:02x}"],
            "Expected one GPIO change while armed")
    require(f"SPI_TRACE frame=7 read=1 addr=6 value={actual:02x}" in log,
            "IRQ bitmap readback differs from the frame trace")
    fault = (ROOT / "logs/spi.fault.log").read_text(encoding="utf-8")
    signature = FAULTS["spi"][3]
    require(fault.startswith(f"project=spi commit={commit}\n") and
            "NEGATIVE CONTROL RTL/spi_gpio_top.vhdl" in fault and
            signature in fault.split("DETECTED intentional fault")[0] and
            fault.endswith(f"DETECTED intentional fault | {signature}\n"),
            "Missing GPIO fault detection evidence")
    bitflip = (ROOT / "logs/spi.bitmap.fault.log").read_text(encoding="utf-8")
    require(bitflip.startswith(f"project=spi commit={commit}\n") and
            f"PROBE_FAIL IRQ bitmap expected={expected:02x} actual={expected ^ 1:02x}" in bitflip and
            bitflip.endswith("DETECTED intentional fault | IRQ bitmap bit 0\n"),
            "Missing one-bit IRQ readback fault detection evidence")


def verify(item):
    project = item["id"].removeprefix("uvm-")
    root = ROOT / project
    log = (ROOT / item["log"]).read_text(encoding="utf-8")
    require(item["commit"] == (root / "commit").read_text().strip(), "Wrong commit")
    require(log.startswith(f"project={project} commit={item['commit']}\n"), "Missing provenance")
    require((root / "LICENSE").read_text().startswith("MIT License"), "License missing")
    files = {p.relative_to(root).as_posix(): p for sub in (
        ("RTL","TB") if project == "spi" else ("rtl","tb"))
        for p in (root / sub).rglob("*") if p.is_file()}
    files["lab_probe.sv"] = ROOT / "checks" / f"{project}.sv"
    hashes = {name: sha256(p.read_bytes()).hexdigest() for name, p in files.items()}
    require(hashes == {p: h for h, p in re.findall(r"^([0-9a-f]{64}) (.+)$", log, re.M)},
            f"{project}: sources differ from recorded run")
    for f in item["files"]:
        require((ROOT / f["path"]).is_file(), "Missing source " + f["path"])
    cases = [name for name, _ in CASES[project]]
    if project == "async":
        cases.append("tb_fifo_directed")
    outputs = log.split("\n$ xsim ")[1:]
    require(log.endswith("PASS ALL\n") and len(outputs) == len(cases)
            and len(cases) - cases.count("base_test") == item["passed"],
            "Test count mismatch")
    for name, output in zip(cases, outputs):
        msg = validate(project, name, output)
        if project == "spi" and name == "basic_test":
            verify_spi_irq(output, item["commit"])
        require(f"PASS {name} | {msg}" in output, "Missing evidence: " + name)
        require(not re.search(r"^(?:ERROR|FATAL|CRITICAL WARNING):|PROBE_FAIL|SVA:|RESULT: FAIL",
                              output, re.I | re.M), "Failure found")
        print("OK", name, msg)


if __name__ == "__main__":
    items = json.loads((ROOT / "index.json").read_text(encoding="utf-8"))
    require({i["id"] for i in items} == {"uvm-" + p for p in SOURCES}, "Project list mismatch")
    for item in items:
        verify(item)

