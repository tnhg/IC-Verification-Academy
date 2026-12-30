"""An independent expected transcript for every command, frame and recorded pin sample."""
from datetime import datetime
from contract import (META,TOP,IV,VVP,COMPILE,TEST,VERDICTS,RTL,boot,mutate,evidence,check,sha,VENDOR)
from pixels import model

MARKS=[(0,x,0) for x in [76,77,78,79,80,81,655,656,751,752,799]]+[
       (0,0,1),(0,639,479),(0,0,480),(0,799,489),(0,0,490),(0,799,491),(0,0,492),(0,799,524),
       (1,0,0),(1,80,0),(1,639,0),(1,640,0),(1,0,490),(1,799,524),(2,0,0),(2,31,0),(2,32,0)]


def trace(fault):
    out=[]
    for i,(f,x,y) in enumerate(MARKS):
        t=80+40*(420000*f+800*y+x)
        mode=0 if t<=3200 else 5 if t<=80+40*800*492 else 3
        active=int(x<640 and y<480)
        hs=int(not 656<=x<752)
        vs=int(not 490<=y<492)
        expected=model((0,5,3)[f],y)[x] if active else 0
        got=255 if fault and i==4 else expected
        out.append(f"TRACE tick={i} ns={t} frame={f} x={x} y={y} sw={mode} active={active} hs={hs} vs={vs}"
                   f" rgb={got:02x} expected={expected:02x}")
        if fault and i==4:
            out+=["FATAL: probe.v:64: RGB frame=0 x=80 y=0 actual=ff expected=fc",
                  "       Time: 3280000  Scope: probe","EXIT 1"]
            return out
        if i+1==len(MARKS) or MARKS[i+1][0]!=f:
            out.append(f"FRAME n={f} active=307200 blank=112800 hs_low=50400 vs_low=1600")
    return out+["PROBE PASS frames=3 slots=1260000 stability=3780000 trace=28",
                "probe.v:85: $finish called at 50400070000 (1ps)","EXIT 0"]


def language():
    out=[]
    for mode in ("2005","2012"):
        good=mode=="2005"
        col="col=0 bars=ff colour=ff" if good else "col=x bars=xx colour=xx"
        first="ff" if good else "xx"
        out+=[f"$ {boot(mode)}","EXIT 0","$ vvp -N startup.vvp",
              f"BOOT ns=10 x=0 active=0 {col} rgb=00",f"BOOT ns=40 x=0 active=1 {col} rgb=00",
              f"BOOT ns=80 x=1 active=1 col=0 bars=ff colour=ff rgb={first}",
              "BOOT ns=120 x=2 active=1 col=0 bars=ff colour=ff rgb=ff"]
        if good:
            out+=["BOOT PASS","startup.v:25: $finish called at 120000 (1ps)","EXIT 0"]
        else:
            out+=["FATAL: startup.v:23: FIRST_PIXEL actual=xx expected=ff",
                  "       Time: 120000  Scope: startup","EXIT 1"]
    return out


def regression(fault):
    out=[]
    if fault:
        out.append("MUTANT REMOVE_VSYNC_GATE "+sha(mutate((VENDOR/TOP).read_bytes())))
    out+=["$ make test","mkdir -p build","iverilog -g2005 -Wall -o build/vga_tb sim/vga_top_tb.v "+RTL,
          "cd build && vvp -n vga_tb"]
    if fault:
        out.extend(f"FAIL visible pixel RGB332: got 0, expected 255 (line 275, pixel {p})" for p in range(147,157))
    out.append("checked 8 patterns: 2457601 visible pixels, 930400 blanking pixels")
    if fault:
        return out+["FAILED with 991863 errors","FATAL: sim/vga_top_tb.v:186: ",
                    "       Time: 151200115000  Scope: vga_top_tb","make: *** [Makefile:12: test] Error 1","EXIT 2"]
    return out+["PASS","sim/vga_top_tb.v:188: $finish called at 151200115000 (1ps)","EXIT 0"]


def validate(folder,raw,name):
    lines=raw.splitlines()
    check(raw.endswith("\n") and datetime.fromisoformat(lines[1]).tzinfo is not None,"Timestamp")
    expected=[META["repo"]+" @ "+META["commit"],lines[1],IV,VVP]
    if name=="language":
        expected+=language()
    else:
        fault=name=="vga.fault"
        expected+=regression(fault)+evidence(name,folder)+["$ "+COMPILE,"EXIT 0","$ "+TEST]+trace(fault)
    for index,(actual,want) in enumerate(zip(lines,expected),1):
        check(actual==want,f"Line {index}: expected {want!r}, got {actual!r}")
    check(len(lines)==len(expected),"Extra or missing transcript lines")
    return VERDICTS[name]
