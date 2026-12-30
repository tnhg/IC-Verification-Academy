from pathlib import Path
import hashlib
import json
import re

ROOT=Path(__file__).resolve().parent
LAB=next(p/"labs/apbi2s" for p in ROOT.parents if (p/"labs/apbi2s/source.json").is_file())
CACHE=ROOT/".runs"
RTL="apb_i2s/rtl/verilog/apb_i2s.v"
CASES={"normal":False,"stuck":True,"masked":True,"preload":False,"resource":True}
MUTATION=(b".d_i(pwdata_i[5:0] & {RX_USE, TX_USE, RX_USE, TX_USE, RX_USE, TX_USE}), .q_o(irq_en));",
          b".d_i((pwdata_i[5:0] & 6'h3b) & {RX_USE, TX_USE, RX_USE, TX_USE, RX_USE, TX_USE}), .q_o(irq_en));")
CMD=("xsim","irq_bash","-R","-f","case.args","-sv_seed","1")

def sha(data):return hashlib.sha256(data).hexdigest()
def verify(value,why):
    if not value:raise ValueError(why)

def source(fault):
    manifest=(LAB/"source.json").read_bytes()
    verify(sha(manifest)=="f10399a9fee143bb30b6485b228fbdb130114e55bb1555f974001fe49bdd822f","APB source manifest changed")
    meta=json.loads(manifest)
    header="UPSTREAM "+meta["repo"]+" "+meta["commit"]+"\n"
    files={}
    for path,digest in sorted(meta["files"].items()):
        if path.endswith(".v") and "/rtl/verilog/" in path:
            data=(LAB/"vendor/apbi2s"/path).read_bytes()
            verify(sha(data)==digest and b"SPDX-License-Identifier: BSD-3-Clause" in data,"RTL mismatch "+path)
            if path==RTL and fault:
                verify(data.count(MUTATION[0])==1 and MUTATION[0] in data.splitlines()[372],"Ambiguous mutant")
                data=data.replace(*MUTATION)
                header+="MUTANT IRQ_EN_STUCK0_BIT2 "+path+":373\n"
            files[Path(path).name]=data
    verify(len(files)==11,"Expected 11 RTL files")
    files["fixture.sv"]=(ROOT/"fixture.sv").read_bytes()
    verify(sha(files["fixture.sv"])=="e306c6d930622006f65ccdee682b4f21866092aa0a4c0e95da1053fc5a222d66","Fixture fingerprint")
    for p,b in files.items():header+=f"SOURCE {p} SHA256 {sha(b)}\n"
    return files,header

def build_cmds(files):
    return [("xvlog","-sv","-L","uvm",*files.keys()),
            ("xelab","-L","uvm","bitlab","-s","irq_bash","-mt","2","-timescale","1ns/1ps")]


def expected(mode):
    """Independently model each full-word APB access and the predicted value before readback."""
    muted=mode in ("preload","masked")
    excluded=mode=="resource"
    hardware_mask=0x3b if CASES[mode] else 0x3f
    rows=[]
    n=0
    physical=desired=errors=or_writes=count=0

    def pin(stage,wr,word=0):
        nonlocal n,physical
        n+=1
        if wr:physical=word&hardware_mask
        data=word if wr else physical
        rows.append(f"BASH_PIN ns={65+30*n} n={n} source={stage} wr={int(wr)} addr=14 strb={'f' if wr else '0'} data={data:08x}")
        return data

    if mode=="preload":
        pin("SETUP",True,4)
        desired=pin("SETUP",False)
    rows.append(f"BASH_START case={mode} mask_bit2={int(muted)} resource_zero={int(excluded)} initial={desired:08x}")
    if not excluded:
        rows.append(f'UVM_INFO <uvm>/xlnx_uvm_package.sv(36549) @ {(70+30*n)*1000}: reporter@@walk [uvm_reg_bit_bash_seq] Verifying bits in register sound.irq_en in map "sound.apb"...')
        mask=0x3b if muted else 0x3f
        for k in range(6):
            if not(mask&(1<<k)):continue
            for _ in range(2):
                old=desired
                write=old^(1<<k)
                pin("BASH",True,write)
                or_writes|=write
                count+=1
                # Auto-prediction: the write predicts RW data. The following
                # read updates the next starting point, even after a mismatch.
                wanted=write&mask
                desired=pin("BASH",False)
                if (desired&mask)!=wanted:
                    errors+=1
                    rows.append(f"UVM_ERROR <uvm>/xlnx_uvm_package.sv(36588) @ {(70+30*n)*1000}: reporter@@walk [uvm_reg_bit_bash_seq] Writing a {(write>>k)&1} in bit #{k} of register \"sound.irq_en\" with initial value 'h{old:016x} yielded 'h{desired&mask:016x} instead of 'h{wanted:016x}")
    rows.append(f"BASH_END writes={count} reads={count} write_or={or_writes:08x} desired={desired:08x} errors={errors}")
    pin("DIRECT",True,4)
    actual=pin("DIRECT",False)
    rows.append(f"BASH_DIRECT expected=00000004 actual={actual:08x} match={int(actual==4)} total={n}")
    ns=70+n*30
    rows.extend([
        f"UVM_INFO <uvm>/xlnx_uvm_package.sv(19968) @ {ns*1000}: reporter [TEST_DONE] 'run' phase is ready to proceed to the 'extract' phase",
        f"UVM_INFO <uvm>/xlnx_uvm_package.sv(13673) @ {ns*1000}: reporter [UVM/REPORT/SERVER] ",
        "--- UVM Report Summary ---","","** Report counts by severity",
        f"UVM_INFO :    {4 if excluded else 5}","UVM_WARNING :    0",
        f"UVM_ERROR :    {errors}","UVM_FATAL :    0","** Report counts by id",
        "[RNTST]     1","[TEST_DONE]     1","[UVM/COMP/NAMECHECK]     1","[UVM/RELNOTES]     1"])
    if not excluded:rows.append(f"[uvm_reg_bit_bash_seq]     {1+errors}")
    rows.extend(["",f'$finish called at time : {ns} ns : File "<uvm>/xlnx_uvm_package.sv" Line 18699',"exit"])
    result="MATCH" if actual==4 else "DETECTED"
    return rows,f"PASS {mode} | BASH {count}W/{count}R UVM_ERROR={errors} | DIRECT {result} read={actual:08x}"

def validate(mode,text):
    files,header=source(CASES[mode])
    verify(text.startswith(header+"$ xvlog "),"Unexpected source, mutation or commit")
    lines=text.splitlines()
    cmds=[*build_cmds(files),CMD]
    verify([l for l in lines if l.startswith("$ ")]==["$ "+" ".join(c) for c in cmds],"Wrong commands")
    verify([l for l in lines if l.startswith("EXIT ")]==["EXIT 0"]*3,"Bad tool exit")
    verify([l for l in lines if l.startswith("INFO: [VRFC 10-2263]")]==[
        f'INFO: [VRFC 10-2263] Analyzing SystemVerilog file "{name}" into library work' for name in files],"Compile inventory")
    verify("Built simulation snapshot irq_bash\nEXIT 0\ncase.args\n-testplusarg CASE="+mode+"\n" in text,"Missing snapshot or case")
    markers=("Vivado Simulator v2023.2","****** xsim v2023.2 (64-bit)","UVM-1.2",
             f"# xsim {{irq_bash}} -testplusarg CASE={mode} -autoloadwcfg -runall -sv_seed 1",
             "Time resolution is 1 ps","run -all","UVM_INFO @ 0: reporter [RNTST] Running test bash_test...")
    verify(all(lines.count(m)==1 for m in markers),"Tool version or run identity")
    warn="WARNING: [XSIM 43-4468] File : <uvm>/xlnx_uvm_package.sv, Line : 25994, RANDC variable size more than 8 bits. This will be treated as a RAND variable instead."
    verify([l for l in lines if re.match(r"^(?:WARNING|ERROR|CRITICAL WARNING|FATAL):",l)]==[warn],"Unexpected build diagnostic")
    start=lines.index(markers[-1])+1
    verify(not any(re.match(r"^(?:BASH_|UVM_(?:WARNING|FATAL|ERROR)|\$(?:fatal|finish))",l) for l in lines[:start]),"Unexpected early event")
    verify(lines[start]=="UVM_INFO <uvm>/xlnx_uvm_package.sv(20867) @ 0: reporter [UVM/COMP/NAMECHECK] This implementation of the component name checks requires DPI to be enabled","Unexpected package notice")
    rows,summary=expected(mode)
    actual=lines[start+1:-2]
    for i,(observed,target) in enumerate(zip(actual,rows),start+2):
        verify(observed.rstrip()==target.rstrip(),f"{mode} line {i} expected {target!r}, got {observed!r}")
    verify(len(actual)==len(rows) and re.fullmatch(r"INFO: \[Common 17-206\] Exiting xsim at [A-Za-z]{3} [A-Za-z]{3} +\d{1,2} \d\d:\d\d:\d\d \d{4}\.\.\.",lines[-2]) and lines[-1]=="EXIT 0","Missing or extra test output")
    return summary

