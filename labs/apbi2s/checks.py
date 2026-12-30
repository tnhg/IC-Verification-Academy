"""Reconstruct the complete transcript, including the upstream failure with a zero exit code."""
from datetime import datetime,timezone
from model import trace
from setup_tools import META,IV,VVP,VENDOR,RTL,SIM,mutation,rtl,check

VERDICTS=("PASS apbi2s | upstream=2 | probe=25 APB, 3 frames, 193 samples | event wins at tick=1065",
          "DETECTED apbi2s | tx_formats PASS, tx_underrun FAILED | IRQ_MISMATCH step=20 tick=1065 expected=1 actual=0")
FMT=(2,8,12,18,16,34,50,14)
BASE_CFG="CONFIG: TX_EN=1 RX_EN=1 TX_FIFO_AW=5 RX_FIFO_AW=5 ADDRW=7 MDELEG_RST=9'h10f DBG_MASK=4'h8 ASYNC_RST_EN=1"
HITS={
    "tx_formats": "write back_to_back pclk_gated fmt_i2s fmt_lj fmt_rj fmt_dsp_a fmt_dsp_b bclk_inv slot16 ratio_256 mclk_off tx_under stop_delayed",
    "tx_underrun":"write read back_to_back pclk_gated fmt_i2s ratio_256 mclk_off tx_under sticky_irq w1c_event_race stop_delayed",
}
def native(test,fault):
    banner=" "+"="*55
    lines=[f"$ cd {SIM} && ./run {test} -seed 71 -nodump","Cleanup...",banner,
           "| Start simulation:             "+test,banner,""," Seed: 71","","Start Verilog simulation..."]
    bad=fault and test=="tx_underrun"
    if test=="tx_formats":
        for default in FMT:
            for inv in (0,1,8,9):
                lines.extend([f"--- FORMAT 0x{default^inv:02x}","PASS:  TX -- 6 frames from frame 0"])
    elif bad:
        lines.append("ERROR: TX_UNDER set again after the racing clear               783760 ns")
    else:
        lines.append("PASS:  TX -- 1 frames from frame 4")
    border=" "+"="*47
    lines.append(border)
    if bad:
        lines.extend(["|               SIMULATION FAILED               |",
                      "|     (some verilog stimulus checks failed)     |"])
    else:
        lines.append("|               SIMULATION PASSED               |")
    lines.extend([border,"","",BASE_CFG,"SIMULATION SEED:          71",""])
    lines.extend("COVERAGE HIT: "+name for name in HITS[test].split())
    finish=90681250 if test=="tx_formats" else 2329260
    lines.extend([f"apb_i2s/bench/verilog/tb_apb_i2s.v:552: $finish called at {finish} (100ps)","EXIT 0"])
    return lines

def validate(raw,fault=False):
    lines=raw.splitlines()
    check(len(lines)>=4 and raw.endswith("\n"),"Incomplete transcript")
    dt=datetime.fromisoformat(lines[1])
    check(dt.tzinfo==timezone.utc and dt.isoformat()==lines[1],"Expected a UTC run time")
    expected=[META["repo"]+" @ "+META["commit"],lines[1],IV,VVP]
    if fault:
        expected.append(mutation((VENDOR/RTL).read_bytes())[1])
    for test in HITS:
        expected.extend(native(test,fault))
    expected.extend(["$ cd . && iverilog -g2012 -s apbi2s_probe -o probe.vvp "+" ".join(rtl())+" probe.sv",
                     "EXIT 0","$ cd . && vvp -N probe.vvp",*trace(fault),"EXIT "+str(int(fault))])
    for i,(actual,want) in enumerate(zip(lines,expected),1):
        check(actual==want,f"Unexpected transcript line {i}: {actual!r} vs {want!r}")
    check(len(expected)==len(lines),"Extra or missing output")
    return VERDICTS[int(fault)]
