"""Try altered timing, payload, command, mode, report and phase evidence in memory."""
import argparse
import re
import subprocess
import sys

from audit import ROOT, IDS, FAULTS, args_for, audit, check, expected, load_manifest, need


def reject(callback,label):
    try:
        callback()
    except ValueError:
        return 1
    raise AssertionError(f"Accepted altered evidence: {label}")


def main():
    audit()
    count=0
    doc=load_manifest()
    sources=(ROOT/doc["source"]).read_text(encoding="utf8").splitlines()
    for row in doc["steps"]:
        span="\n".join(sources[row["line"]-1:row["end"]])
        expected_anchor={
            "start":"run_test(", "build":"::create(\"drv\"", "connect":"mon.ap.connect",
            "raise":"phase.raise_objection", "plan":"send(1, 1, 8'h3c, 1);",
            "drive":"seq_item_port.item_done", "pin":"LAB_PIN", "monitor":"ap.write(t);",
            "score":"model[t.wa] = t.wd", "drain":"published.wait_trigger",
            "drop":"phase.drop_objection", "check":"MISSING_SAMPLE"
        }[row["id"]]
        need(expected_anchor in span,"Step "+row["id"])
    need(len(doc["steps"])==12 and len(doc["components"])==9,"Missing assembly stage")
    all_logs={k:(ROOT/f"logs/{k}.log").read_text(encoding="utf8") for k in IDS}
    for name,log in all_logs.items():
        rows,values=expected(name)
        need(rows==check(name,log),"Incorrect reference")
        need(len([r for r in rows if r.startswith("LAB_MON ")])==values["samples"],"Sample count")
        for alt in IDS:
            if alt!=name:
                count+=reject(lambda:check(alt,log),f"{name} as {alt}")
        changes=[
            ("SOURCE src/classroom.sv SHA256 ","SOURCE src/classroom.sv SHA256 0"),
            ("SOURCE labs/peripheral/","SOURCE labs/other/"),
            ("$ xvlog -sv -L uvm","$ xvlog -sv"),("Vivado Simulator v2023.2","Vivado Simulator v2024.1"),
            ("Built simulation snapshot ram_lab","Built simulation snapshot unrelated"),
            ("EXIT 0","EXIT 1"),("-testplusarg CASE="+name,"-testplusarg CASE=other"),
            ("# xsim {ram_lab} ","# xsim {other} "),
            ("UVM-1.2","UVM-unknown"),("Running test ram_test","Running test wrong"),
            ("[TEST_DONE]","[WRONG_DONE]"),("UVM_ERROR :","UVM_ERROR classroom.sv(1) unexpected\nUVM_ERROR :"),
            ("UVM_FATAL :    0","UVM_FATAL :    1"),
            ("UVM_WARNING :    0","UVM_WARNING :    1"),
            ("[RNTST]     1","[RNTST]     0"),
            ("$finish called at time","$finish missing"),("exit\nINFO: [Common","FATAL: WATCHDOG\nINFO: [Common"),
            ("Using 4 slave threads.","WARNING: unexpected"),
            ("Exiting xsim at","did not end at")
        ]
        for row in rows:
            changes.extend([(row+"\n",""),(row+"\n",(row+"\n")*2)])
            for key in re.findall(r" (\w+)=",row):
                changes.append((row,row.replace(" "+key+"="," "+key+"=9",1)))
        for a,b in zip(rows[2:-2],rows[3:-1]):
            changes.append((a+"\n"+b,b+"\n"+a))
        if name in FAULTS:
            code,_,reason=FAULTS[name]
            changes.extend([("["+code+"] "+reason,"["+code+"] different reason"),
                            ("["+code+"]     1","["+code+"]     0"),
                            ("UVM_ERROR :    1","UVM_ERROR :    0")])
        if name=="early":
            changes.extend([("want=3c got=xx","want=3c got=3c"),("want=c3 got=3c","want=c3 got=c3")])
        for old,new in changes:
            altered=log.replace(old,new,1)
            need(altered!=log,"Missing corruption target: "+old)
            count+=reject(lambda:check(name,altered),name+" "+old)
    print(f"PASS firstuvm 4 archives, 9 component spans, 12 teaching steps, {count} corruptions rejected")
    for mode in ("NORMAL","", "normal/early","-f", "early --record","../src/classroom.sv","normal\nFAULT"):
        reject(lambda:args_for(mode),"bad mode")
    # The public entry accepts names only. These probes stop at argument parsing.
    for argv in (["normal","--record"],["--unknown"],["x"],["normal","--source","src/classroom.sv"]):
        p=subprocess.run([sys.executable,"-B",str(ROOT/"run.py"),*argv],
                         capture_output=True,stdin=subprocess.DEVNULL,timeout=10)
        need(p.returncode==2 and b"usage:" in p.stderr and not p.stdout,"Unexpected flags accepted")
    print("PASS 7 malformed case IDs and 4 invalid CLI argument sets rejected without simulation")


if __name__=="__main__":
    main()
