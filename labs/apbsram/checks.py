"""Small regression checker. Exit status alone never counts as detection."""
import re
from setup_tools import check,digest,IV,VVP,ORIGIN,MUTANT,MUT_SHA,RTL
from model import trace

VERDICTS=("PASS apbsram | upstream=2 | directed=1163 seed1=17109 | probe=48 clocks 21 APB starts=4 completed=3 aborted=1",
          "DETECTED apbsram | directed errors=58 seed1 errors=7 | RDATA_MISMATCH tick=47 read=2 expected=12345678 actual=deadbeef")
EV="EVENTS ops=420 start_ok=424 start_err_en=301 start_err_busy=30 ignored_busy=146 setclr_done=6 reset_busy=4 pslverr=287 rdata_reads=41"


def validate(text,fault=False):
    actual=text.splitlines()
    failures=[l for l in actual if l.startswith("FAIL:")]
    if fault:
        check(len(failures)==65 and digest("\n".join(failures).encode())=="9ee18a5391583e72a2eedf8d9feb330641e5925d1f0d5941b686ac856a51d011","Wrong upstream failures")
        check(all(re.fullmatch(r"FAIL: (RDATA data|PRDATA): got [0-9a-f]{8} expected [0-9a-f]{8} \(t=\d+\)",l)
                  and l.split("got ")[1][:8]!=l.split("expected ")[1][:8] for l in failures),"Bad failure data")
    else:
        check(not failures,"Upstream failure on good design")
    expected=[ORIGIN,IV,VVP]
    if fault:expected.append(f"MUTANT {MUTANT} rtl/sram_ctrl.sv:23 {MUT_SHA}")
    def command(name,source,args=""):
        path=f"sim/{name}.vvp"
        expected.extend([f"$ iverilog -g2012 -o {path} {' '.join(RTL)} {source}","","EXIT 0",f"$ vvp {path}"+args])
    command("apb_tb","tb/apb_tb.sv")
    expected.extend(failures[:58])
    expected.extend(["1163 checks, 58 errors" if fault else "1163 checks, 0 errors",
                     "TESTS FAILED" if fault else "ALL TESTS PASSED",
                     "tb/apb_tb.sv:290: $finish called at 23906000 (1ps)","EXIT 0"])
    command("apb_rand_tb","tb/apb_rand_tb.sv"," +seed=1 +n=3000")
    expected.extend(failures[58:])
    expected.extend([EV,"RESULT: FAIL seed=1 checks=17109 errors=7" if fault else "RESULT: PASS seed=1 checks=17109",
                     "tb/apb_rand_tb.sv:316: $finish called at 82236000 (1ps)","EXIT 0"])
    command("probe","probe.sv")
    expected.extend(trace(fault))
    if fault:
        expected.extend(["RDATA_MISMATCH tick=47 read=2 expected=12345678 actual=deadbeef",
                         "FATAL: probe.sv:38: Read changed memory",
                         "       Time: 481000  Scope: apbsram_probe.step","EXIT 1"])
    else:
        expected.extend(["SRAM_END clocks=48 apb=21 starts=4 completions=3 rdata_checks=2",
                         "probe.sv:74: $finish called at 481000 (1ps)","EXIT 0"])
    for i,(a,b) in enumerate(zip(actual,expected),1):
        check(a==b,f"line {i} expected {b!r}, got {a!r}")
    check(len(actual)==len(expected),"Truncated or appended evidence")
    return VERDICTS[int(fault)]
