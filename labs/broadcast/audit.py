"""Predict each callback from direct binding order and model aliases independently of the SV."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

BASE=Path(__file__).resolve().parent
ID="broadcast-alias"
CMDS=(("xvlog","-sv","-L","uvm","fanout.sv"),
      ("xelab","-timescale","1ns/1ps","-L","uvm","fanout","-s","fanout_lab","-mt","4"))
ORDER=((0,0),(0,1),(1,0),(1,1))


def check(ok,why):
    if not ok:
        raise ValueError(why)


def cmd(named,wired,fault):
    result=["xsim","fanout_lab","-sv_seed","1","-runall"]
    for bit,arg in ((named,"READ_NAME"),(wired,"READ_WIRE"),(fault,"FAULT")):
        if bit:
            result+=["-testplusarg",arg]
    return result


def header():
    return "SOURCE fanout.sv SHA256 "+sha256((BASE/"fanout.sv").read_bytes()).hexdigest()+"\n"


def summary(fault):
    return f"RESULT sent=2 edit=2 read=2 changed={2*fault} first={int(fault)} end_ns=11"


def rows(named,wired,fault):
    # In the fixed XSim package, the two resolved imp names are string keys.
    # Sort by actual names. connect() text only enters the wire diagnostic.
    names={"edit":"zz" if named else "aa","read":"aa" if named else "zz"}
    seq=sorted(names,key=names.get)
    out=[f"FAN_LINK fault={fault} read_name={named} read_wire={wired} edit={names['edit']} read={names['read']} "
         "size=2 if0=uvm_test_top.aa.sink if1=uvm_test_top.zz.sink"]
    actions=("mutate","mutate_rebind") if fault else ("rebind","private_copy")
    for n,(initial,mode) in enumerate(zip((0xa5,0x3c),actions),1):
        stamp=5*n
        source={"data":initial}
        out.append(f"FAN_SEND ns={stamp} n={n} action={mode} data={initial:02x}")
        for call,role in enumerate(seq,1):
            handle=source
            out.append(f"FAN_IN ns={stamp} n={n} call={call} role={role} tap={names[role]} same=1 data={handle['data']:02x}")
            if role=="read":
                raw=handle
                outer={"child":handle}
                private=dict(handle)
            else:
                if mode=="private_copy":
                    handle=dict(handle)
                if mode!="rebind":
                    handle["data"] ^= 255
                if mode in ("rebind","mutate_rebind"):
                    handle={"data":0xe7}
            out.append(f"FAN_OUT ns={stamp} n={n} call={call} role={role} same={int(handle is source)} "
                       f"local={handle['data']:02x} published={source['data']:02x}")
        out.append(f"FAN_RETURN ns={stamp} n={n} calls=2 data={source['data']:02x}")
        out.append(f"FAN_SAVE ns={stamp+1} n={n} raw={raw['data']:02x} child={outer['child']['data']:02x} "
                   f"snap={private['data']:02x} same_raw={int(raw is source)} "
                   f"same_child={int(outer['child'] is source)} same_snap={int(private is source)}")
        changed=int(source["data"]!=initial)
        check(changed==fault,"Internal reference error")
        out.append(f"FAN_CHECK ns={stamp+1} n={n} want={initial:02x} got={source['data']:02x} changed={changed}")
        if changed:
            out.append(f"UVM_ERROR fanout.sv(152) @ {(stamp+1)*1000}: uvm_test_top [READ_ONLY] packet {n} changed by subscriber")
    out.append(summary(fault))
    return out


def verify(build,records,fault):
    check(build.startswith(header()),"Source identity")
    check([s for s in build.splitlines() if s.startswith(("$ ","EXIT "))]==
          [s for c in CMDS for s in ("$ "+" ".join(c),"EXIT 0")],"Build commands")
    for item in ("Vivado Simulator v2023.2","Compiling package uvm.uvm_pkg",
                 "Compiling module work.fanout","Built simulation snapshot fanout_lab"):
        check(build.count(item)==1,"Missing "+item)
    check(not re.search(r"(?m)^(?:FAN_|RESULT|UVM_|ERROR|FATAL)",build),"Build contains misplaced records")
    check(len(records)==4,"Expected four direct binding variants")
    for (named,wired),record in zip(ORDER,records):
        args=cmd(named,wired,fault)
        sim="$ xsim "+record
        lines=sim.splitlines()
        key=f"names={named}, wire={wired}, fault={fault}"
        check([s for s in lines if s.startswith(("$ ","EXIT "))]==["$ "+" ".join(args),"EXIT 0"] and
              lines[-1]=="EXIT 0","Simulator exit "+key)
        launch="# xsim {fanout_lab} "+(" ".join(args[5:])+" " if len(args)>5 else "")+"-autoloadwcfg -runall -sv_seed 1"
        check([s for s in lines if s.startswith("# xsim ")]==[launch],"Actual simulator options "+key)
        check(not re.search(r"(?m)^(?:ERROR|FATAL|WATCHDOG|SOURCE |%Error)",sim),"Unexpected tool error")
        for marker in ("UVM-1.2","UVM_INFO @ 0: reporter [RNTST] Running test fanout_test...",
                       "--- UVM Report Summary ---","$finish called at time : 11 ns : File ",
                       "SW Build 4029153","[UVM/REPORT/SERVER]"):
            check(sim.count(marker)==1,"Missing or repeated "+marker)
        expected=rows(named,wired,fault)
        observed=[line for line in lines if line.startswith(("FAN_","RESULT")) or
                  (line.startswith(("UVM_ERROR","UVM_WARNING","UVM_FATAL")) and " :" not in line)]
        check(observed==expected,"Callback history differs "+key)
        check(lines.index(expected[-1])<lines.index("--- UVM Report Summary ---"),"Premature summary")
        check([s for s in lines if re.match(r"^UVM_\w+ :",s)]==
              ["UVM_INFO :    4","UVM_WARNING :    0",f"UVM_ERROR :    {2*fault}","UVM_FATAL :    0"],"Severity counts")
        check([s for s in lines if s.startswith("[")]==(["[READ_ONLY]     2"] if fault else [])+
              ["[RNTST]     1","[TEST_DONE]     1","[UVM/COMP/NAMECHECK]     1","[UVM/RELNOTES]     1"],
              "UVM ID summary")
        check(len([s for s in lines if s.startswith("UVM_INFO ") and " :" not in s])==5,
              "UVM messages differ")


def audit(folder=BASE/"logs"):
    artifacts={"fanout.sv":sha256((BASE/"fanout.sv").read_bytes()).hexdigest()}
    prefix=None
    for fault,name in enumerate(("normal","fault")):
        data=(folder/(name+".log")).read_bytes()
        text=data.decode("utf8")
        check(text.endswith("EXIT 0\n"),"Incomplete "+name)
        build,*record=text.split("\n$ xsim ")
        verify(build,record,fault)
        check(prefix is None or prefix==build,"Two builds mixed")
        prefix=build
        artifacts["logs/"+name+".log"]=sha256(data).hexdigest()
    case=json.loads((BASE/"cases.json").read_bytes())
    check(len(case)==1,"Wrong number of exercises")
    c=case[0]
    check((c["id"],c["lesson"],c["file"],c["log"],c["faultLog"],c["result"],c["faultResult"])==
          (ID,"uvm-analysis-alias","fanout.sv","logs/normal.log","logs/fault.log",summary(0),summary(1)),"Exercise metadata")
    check(c["options"][c["answer"]]=="5A、5A、A5","Question answer")
    if folder.resolve()==(BASE/"logs").resolve():
        check(artifacts==json.loads((BASE/"evidence.json").read_bytes()),"Archive fingerprints")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fresh",action="store_true")
    opts=parser.parse_args()
    audit(BASE/(".runs" if opts.fresh else "logs"))
    print("PASS broadcast-alias: XSim UVM 1.2, 4 normal + 4 detected, 16 publications, 32 synchronous callbacks, 8 READ_ONLY errors.")
